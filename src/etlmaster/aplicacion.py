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
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from etlmaster import bases_datos, fuentes_web
from etlmaster.asistencia import correcciones_error, deducir_desde_ejemplos, sugerir_siguiente
from etlmaster.dominio import (
    Carga,
    Columna,
    Conexion,
    CopiaInforme,
    Fuente,
    Informe,
    Nodo,
    Proyecto,
    Salida,
    Tabla,
)
from etlmaster.flujo import ejecutar_flujo, validar_flujo
from etlmaster.formatos import (
    escribir_csv,
    escribir_json,
    escribir_ods,
    escribir_tsv,
    escribir_xlsx,
    escribir_xml,
    leer_archivo,
)
from etlmaster.tipos import aviso_tipos, convertir, detectar_tipos, es_vacio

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
    limpio = re.sub(r'[\\/:*?"<>|]+', "-", nombre).strip(" .-") or "descarga"
    if limpio.lower().endswith(f".{formato}"):
        return limpio
    return f"{limpio}.{formato}"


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


class Servicio:
    """Servicio de aplicación con repositorio y reloj inyectados."""

    def __init__(
        self,
        repo: Any,
        reloj: Callable[[], datetime] | None = None,
        retencion_cargas: int | None = None,
    ) -> None:
        """Guarda las dependencias inyectadas.

        Args:
            repo: repositorio que implementa el puerto ``Repositorio``.
            reloj: función que da la fecha y hora actual consciente de zona;
                por defecto, la hora UTC del servidor.
            retencion_cargas: cargas que se conservan por fuente; 0 conserva
                todas. Si no se pasa, se lee de la configuración
                (``ETLMASTER_RETENCION_CARGAS``, 0 por defecto).

        Raises:
            ValueError: si la retención es negativa.
        """
        self.repo = repo
        self.reloj = reloj or (lambda: datetime.now(UTC))
        if retencion_cargas is None:
            from etlmaster.config import obtener_config

            retencion_cargas = obtener_config().retencion_cargas
        if retencion_cargas < 0:
            raise ValueError(
                "La retención de cargas no puede ser negativa: "
                "0 conserva todas y N conserva las N más recientes."
            )
        self.retencion_cargas = retencion_cargas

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
        aviso: dict = {"total": 0, "detalle": []}
        if ultima is not None:
            filas = self.repo.filas_de_carga(ultima.id)
            aviso = aviso_tipos([columna.nombre for columna in fuente.columnas], filas)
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
            filas = self.repo.filas_de_carga(ultima.id) if ultima else []
            nombres = [columna.nombre for columna in fuente.columnas]
            completas = tuple({nombre: fila.get(nombre) for nombre in nombres} for fila in filas)
            tablas[fuente.id] = Tabla(columnas=tuple(fuente.columnas), filas=completas)
        return tablas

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

    def crear_proyecto(self, nombre: str) -> dict:
        """Crea un proyecto vacío.

        Args:
            nombre: nombre visible del proyecto.

        Returns:
            Dict del proyecto con sus conteos a cero.

        Raises:
            ValueError: si el nombre viene vacío.
        """
        nombre_limpio = (nombre or "").strip()
        if not nombre_limpio:
            raise ValueError("Pon un nombre al proyecto para poder crearlo.")
        proyecto = Proyecto(id=_nuevo_id(), nombre=nombre_limpio, creado_en=self._ahora())
        self.repo.guardar_proyecto(proyecto)
        self.repo.registrar_actividad(
            proyecto.id, f"Proyecto «{proyecto.nombre}» creado.", self._ahora()
        )
        return {
            "id": proyecto.id,
            "nombre": proyecto.nombre,
            "creado_en": proyecto.creado_en.isoformat(),
            "num_fuentes": 0,
            "num_nodos": 0,
            "num_salidas": 0,
        }

    def listar_proyectos(self) -> list[dict]:
        """Lista los proyectos con sus conteos.

        Returns:
            Lista de dicts {id, nombre, creado_en, num_fuentes, num_nodos,
            num_salidas}.
        """
        resultado = []
        for proyecto in self.repo.listar_proyectos():
            nodos, _conexiones = self.repo.cargar_flujo(proyecto.id)
            resultado.append(
                {
                    "id": proyecto.id,
                    "nombre": proyecto.nombre,
                    "creado_en": proyecto.creado_en.isoformat(),
                    "num_fuentes": len(self.repo.listar_fuentes(proyecto.id)),
                    "num_nodos": len(nodos),
                    "num_salidas": len(self.repo.listar_salidas(proyecto.id)),
                }
            )
        return resultado

    def borrar_proyecto(self, proyecto_id: str) -> None:
        """Borra un proyecto y todo lo suyo.

        Args:
            proyecto_id: id del proyecto.

        Raises:
            ValueError: si el proyecto no existe.
        """
        self._proyecto_o_error(proyecto_id)
        self.repo.borrar_proyecto(proyecto_id)

    def detalle_proyecto(self, proyecto_id: str) -> dict:
        """Devuelve el proyecto con sus fuentes y el total de avisos.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {id, nombre, creado_en, avisos_total, fuentes}, donde
            avisos_total suma los avisos de la última carga de cada fuente.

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
            "creado_en": proyecto.creado_en.isoformat(),
            "avisos_total": avisos_total,
            "fuentes": [self._detalle_fuente(fuente) for fuente in fuentes],
        }

    # -- Fuentes: llegada en bruto ----------------------------------------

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
                    f"Ya hay una fuente con ese nombre en este proyecto: «{fuente.nombre}»."
                )
        for fuente in existentes:
            if fuente.origen == "archivo" and fuente.huella_sha256 == huella:
                raise ValueError(
                    "Ya hay una fuente con el mismo contenido en este proyecto "
                    f"(se subió como «{fuente.nombre}»)."
                )
        columnas_nombres, filas = leer_archivo(nombre, contenido)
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
        return self._detalle_fuente(fuente)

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
            f"Esa tabla ya está en este proyecto: «{tabla}» de {tipo['nombre']}.",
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
            "Esa dirección de API ya está en este proyecto.",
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
            "Esa dirección web ya está en este proyecto.",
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
            f"Esa hoja y pestaña ya están en este proyecto: «{titulo}» · {pestana}.",
        )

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
            ValueError: si la fuente no existe, el archivo es idéntico a la
                última carga, coincide con otra fuente o está corrupto.
        """
        fuente = self._fuente_o_error(proyecto_id, fuente_id)
        nombre = Path(nombre_archivo or fuente.nombre).name.strip() or fuente.nombre
        huella = hashlib.sha256(contenido).hexdigest()
        if huella == fuente.huella_sha256:
            raise ValueError(
                "Ese archivo es idéntico a la última carga de "
                f"«{fuente.nombre}»; no hace falta volver a cargarlo."
            )
        for otra in self.repo.listar_fuentes(proyecto_id):
            if otra.id != fuente.id and otra.huella_sha256 == huella:
                raise ValueError(
                    "Ya hay una fuente con el mismo contenido en este proyecto "
                    f"(se subió como «{otra.nombre}»)."
                )
        columnas_nombres, filas = leer_archivo(nombre, contenido)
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
        return self._detalle_fuente(actualizada)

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
        self, proyecto_id: str, fuente_id: str, limite: int = 100, desde: int = 0
    ) -> dict:
        """Devuelve filas en bruto de la última carga de una fuente.

        Args:
            proyecto_id: id del proyecto.
            fuente_id: id de la fuente.
            limite: máximo de filas a devolver.
            desde: primera fila a devolver, desde 0.

        Returns:
            Dict {columnas, filas, total, desde, mostrando}.

        Raises:
            ValueError: si la fuente no existe o la paginación no vale.
        """
        fuente = self._fuente_o_error(proyecto_id, fuente_id)
        self._validar_paginacion(limite, desde)
        ultima = self.repo.ultima_carga(fuente_id)
        filas = self.repo.filas_de_carga(ultima.id) if ultima else []
        pagina = filas[desde : desde + limite]
        return {
            "columnas": _columnas_a_dicts(fuente.columnas),
            "filas": pagina,
            "total": len(filas),
            "desde": desde,
            "mostrando": len(pagina),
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
        return Nodo(
            id=str(dato.get("id") or _nuevo_id()),
            proyecto_id=proyecto_id,
            tipo=dato.get("tipo"),
            accion=dato.get("accion"),
            fuente_id=dato.get("fuente_id"),
            nombre=dato.get("nombre") or "",
            parametros=dict(dato.get("parametros") or {}),
            x=float(dato.get("x") or 0),
            y=float(dato.get("y") or 0),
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
        return Conexion(
            id=str(dato.get("id") or _nuevo_id()),
            proyecto_id=proyecto_id,
            origen_id=dato.get("origen_id"),
            destino_id=dato.get("destino_id"),
            salida=dato.get("salida") or "correcta",
            puerto=int(dato.get("puerto") or 0),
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
        self.repo.guardar_flujo(proyecto_id, nodos_dominio, conexiones_dominio)
        salidas_anteriores = {
            salida.nodo_id: salida for salida in self.repo.listar_salidas(proyecto_id)
        }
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

    def vista_previa(self, proyecto_id: str, nodo_id: str, limite: int = 15) -> dict:
        """Ejecuta el flujo hasta un nodo y devuelve su vista previa.

        Args:
            proyecto_id: id del proyecto.
            nodo_id: id del nodo a previsualizar.
            limite: máximo de filas buenas a devolver.

        Returns:
            Dict {columnas, filas, total, mostrando, filas_error,
            total_filas_error, avisos, descartadas}.

        Raises:
            ValueError: si el proyecto o el nodo no existen, o el nodo no
                se puede ejecutar con sus parámetros.
        """
        self._proyecto_o_error(proyecto_id)
        self._validar_paginacion(limite, 0)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        nodo = next((n for n in nodos if n.id == nodo_id), None)
        if nodo is None:
            raise ValueError("Ese nodo no existe en el lienzo de este proyecto.")
        resultado = self._ejecutar(proyecto_id, hasta_nodo_id=nodo_id)[nodo_id]
        filas = list(resultado.tabla.filas)
        pagina = filas[:limite]
        filas_error = list(resultado.filas_error)
        return {
            "columnas": _columnas_a_dicts(resultado.tabla.columnas),
            "filas": pagina,
            "total": len(filas),
            "mostrando": len(pagina),
            "filas_error": [
                {
                    "fila": dict(error.fila),
                    "columnas_malas": list(error.columnas_malas),
                    "motivo": error.motivo,
                }
                for error in filas_error[:50]
            ],
            "total_filas_error": len(filas_error),
            "avisos": list(resultado.avisos),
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

    def listar_salidas(self, proyecto_id: str) -> list[dict]:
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
        try:
            resultados = self._ejecutar(proyecto_id)
        except Exception as error:  # el esquema guardado se sigue mostrando
            resultados = {}
            aviso_error = str(error)
        else:
            aviso_error = None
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
                    "total_filas_error": len(resultado.filas_error) if resultado else 0,
                    "avisos": list(resultado.avisos)
                    if resultado
                    else ([aviso_error] if aviso_error else []),
                }
            )
        return listado

    def _tabla_salida(self, proyecto_id: str, salida: Salida) -> Tabla:
        """Ejecuta el flujo y devuelve la tabla resultante de una salida.

        Args:
            proyecto_id: id del proyecto.
            salida: salida cuyo resultado se pide.

        Returns:
            Tabla con las filas buenas que llegan a la salida.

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
        return resultado.tabla

    def resultado_salida(
        self,
        proyecto_id: str,
        salida_id: str,
        limite: int = 100,
        desde: int = 0,
        buscar: str = "",
    ) -> dict:
        """Devuelve las filas de una salida, con búsqueda y paginación.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida.
            limite: máximo de filas a devolver.
            desde: primera fila a devolver, desde 0.
            buscar: texto a buscar en cualquier columna, sin distinguir
                mayúsculas; vacío devuelve todo.

        Returns:
            Dict {columnas, filas, total, desde, mostrando}; total cuenta
            las filas que coinciden con la búsqueda.

        Raises:
            ValueError: si la salida no existe o la paginación no vale.
        """
        salida = self._salida_o_error(proyecto_id, salida_id)
        self._validar_paginacion(limite, desde)
        tabla = self._tabla_salida(proyecto_id, salida)
        filas = list(tabla.filas)
        texto = (buscar or "").strip().casefold()
        if texto:

            def coincide(valor: Any) -> bool:
                if valor is None:
                    return False
                visible = ("sí" if valor else "no") if isinstance(valor, bool) else str(valor)
                return texto in visible.casefold()

            filas = [fila for fila in filas if any(coincide(valor) for valor in fila.values())]
        pagina = filas[desde : desde + limite]
        return {
            "columnas": _columnas_a_dicts(tabla.columnas),
            "filas": pagina,
            "total": len(filas),
            "desde": desde,
            "mostrando": len(pagina),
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
                        f"«{salida.nombre}». Elige columnas de su esquema."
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

    def _tabla_informe(self, proyecto_id: str, informe: Informe) -> tuple[Tabla, str | None]:
        """Calcula la tabla dinámica de un informe en este momento.

        Args:
            proyecto_id: id del proyecto.
            informe: informe a calcular.

        Returns:
            Par (tabla, aviso): aviso llano si se ignoraron valores no
            numéricos al sumar, o None si no hubo nada que avisar.

        Raises:
            ValueError: si la salida del informe no existe o el flujo no se
                puede ejecutar.
        """
        salida = self._salida_o_error(proyecto_id, informe.salida_id)
        tabla = self._tabla_salida(proyecto_id, salida)
        tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
        if informe.medida == "sumar":
            nombre_medida = f"total de {informe.campo_medida}"
            tipo_medida = "numero"
        else:
            nombre_medida = "filas"
            tipo_medida = "entero"
        columnas = tuple(
            [Columna(nombre=campo, tipo=tipos.get(campo, "texto")) for campo in informe.agrupar]
            + [Columna(nombre=nombre_medida, tipo=tipo_medida)]
        )
        grupos: dict[tuple, Any] = {}
        ignorados = 0
        for fila in tabla.filas:
            clave = tuple(fila.get(campo) for campo in informe.agrupar)
            if informe.medida == "sumar":
                valor = fila.get(informe.campo_medida)
                if es_vacio(valor):
                    grupos.setdefault(clave, 0)
                    continue
                try:
                    numero = convertir(valor, "numero")
                except ValueError:
                    ignorados += 1
                    grupos.setdefault(clave, 0)
                    continue
                grupos[clave] = grupos.get(clave, 0) + numero
            else:
                grupos[clave] = grupos.get(clave, 0) + 1

        def clave_orden(clave: tuple) -> tuple:
            partes = []
            for valor in clave:
                if valor is None:
                    partes.append((2, 0.0, ""))
                elif isinstance(valor, (int, float)):  # bool es subclase de int
                    partes.append((0, float(valor), ""))
                else:
                    partes.append((1, 0.0, str(valor).casefold()))
            return tuple(partes)

        filas = []
        for clave in sorted(grupos, key=clave_orden):
            total = grupos[clave]
            if isinstance(total, float):
                total = round(total, 10)
            fila = dict(zip(informe.agrupar, clave, strict=True))
            fila[nombre_medida] = total
            filas.append(fila)
        aviso = None
        if ignorados:
            aviso = (
                f"Se han ignorado {ignorados} "
                f"{_plural(ignorados, 'valor no numérico', 'valores no numéricos')} "
                f"de «{informe.campo_medida}» al sumar."
            )
        return Tabla(columnas=columnas, filas=tuple(filas)), aviso

    def _detalle_informe(self, proyecto_id: str, informe: Informe) -> dict:
        """Construye el detalle visible de un informe con su tabla dinámica.

        Args:
            proyecto_id: id del proyecto.
            informe: informe a detallar.

        Returns:
            Dict con la tabla calculada ahora, el aviso si lo hay y las
            copias congeladas con fecha y destino.
        """
        salida = self.repo.obtener_salida(informe.salida_id)
        try:
            tabla, aviso = self._tabla_informe(proyecto_id, informe)
            tabla_dict = {
                "columnas": _columnas_a_dicts(tabla.columnas),
                "filas": list(tabla.filas),
            }
        except ValueError as error:
            tabla_dict = {"columnas": [], "filas": []}
            aviso = str(error)
        return {
            "id": informe.id,
            "nombre": informe.nombre,
            "salida_id": informe.salida_id,
            "salida_nombre": salida.nombre if salida else "",
            "agrupar": list(informe.agrupar),
            "medida": informe.medida,
            "campo_medida": informe.campo_medida,
            "tabla": tabla_dict,
            "aviso": aviso,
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

    def crear_informe(
        self,
        proyecto_id: str,
        nombre: str,
        salida_id: str,
        agrupar: list[str],
        medida: str,
        campo_medida: str | None = None,
    ) -> dict:
        """Añade un informe al dashboard, agrupando una salida.

        Args:
            proyecto_id: id del proyecto.
            nombre: nombre visible del informe.
            salida_id: salida de la que salen los datos.
            agrupar: 1 o 2 campos del esquema de la salida.
            medida: contar (filas por grupo) o sumar un campo.
            campo_medida: campo a sumar; obligatorio si la medida es sumar.

        Returns:
            Detalle del informe con su tabla ya calculada.

        Raises:
            ValueError: si la salida no existe, el nombre viene vacío, los
                campos no están en el esquema o la medida no vale.
        """
        self._proyecto_o_error(proyecto_id)
        salida = self._salida_o_error(proyecto_id, salida_id)
        nombre_limpio = (nombre or "").strip()
        if not nombre_limpio:
            raise ValueError("Pon un nombre al informe para poder añadirlo.")
        campos = [campo for campo in (agrupar or []) if campo]
        if not 1 <= len(campos) <= 2:
            raise ValueError("Elige 1 o 2 campos para agrupar el informe.")
        esquema = [columna.nombre for columna in salida.esquema]
        if not esquema:
            esquema = [
                columna.nombre for columna in self._tabla_salida(proyecto_id, salida).columnas
            ]
        for campo in campos:
            if campo not in esquema:
                raise ValueError(
                    f"El campo «{campo}» no está en la salida «{salida.nombre}». "
                    "Elige uno de su esquema."
                )
        if medida not in ("contar", "sumar"):
            raise ValueError("La medida del informe solo puede ser contar o sumar.")
        if medida == "sumar":
            if not campo_medida:
                raise ValueError("Elige el campo que quieres sumar en el informe.")
            if campo_medida not in esquema:
                raise ValueError(
                    f"El campo «{campo_medida}» no está en la salida «{salida.nombre}». "
                    "Elige uno de su esquema."
                )
        else:
            campo_medida = None
        informe = Informe(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            salida_id=salida_id,
            nombre=nombre_limpio,
            agrupar=tuple(campos),
            medida=medida,
            campo_medida=campo_medida,
            creado_en=self._ahora(),
        )
        self.repo.guardar_informe(informe)
        self.repo.registrar_actividad(
            proyecto_id, f"Informe «{nombre_limpio}» añadido al dashboard.", self._ahora()
        )
        return self._detalle_informe(proyecto_id, informe)

    def borrar_informe(self, proyecto_id: str, informe_id: str) -> None:
        """Quita un informe del dashboard con sus copias congeladas.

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
        """Exporta una copia congelada del informe y devuelve el archivo.

        La tabla se calcula en este momento y queda guardada tal cual, con
        fecha y destino, aunque después cambien los datos.

        Args:
            proyecto_id: id del proyecto.
            informe_id: id del informe.
            formato: csv o xlsx.

        Returns:
            Tupla (bytes, nombre de archivo, tipo MIME).

        Raises:
            ValueError: si el informe no existe o el formato no se admite.
        """
        informe = self._informe_o_error(proyecto_id, informe_id)
        formato = (formato or "").lower()
        if formato not in ("csv", "xlsx"):
            raise ValueError("La copia del informe solo se puede exportar como CSV o XLSX.")
        tabla, _aviso = self._tabla_informe(proyecto_id, informe)
        ahora = self._ahora()
        copia = CopiaInforme(
            id=_nuevo_id(),
            informe_id=informe.id,
            fecha=ahora,
            destino=f"archivo {formato.upper()}",
            formato=formato,
        )
        self.repo.guardar_copia(copia, [dict(fila) for fila in tabla.filas])
        self.repo.registrar_actividad(
            proyecto_id,
            f"Copia del informe «{informe.nombre}» exportada como {copia.destino}.",
            ahora,
        )
        return (
            _ESCRITORES[formato](tabla),
            _nombre_descarga(informe.nombre, formato),
            _MIMES[formato],
        )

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
                "titulo": "Actividad reciente",
                "valor": valor_actividad,
                "detalle": detalle_actividad,
            },
        ]
        return {
            "elementos": elementos,
            "informes": [
                self._detalle_informe(proyecto_id, informe)
                for informe in self.repo.listar_informes(proyecto_id)
            ],
            "salidas": [
                {"id": salida["id"], "nombre": salida["nombre"], "esquema": salida["esquema"]}
                for salida in salidas
            ],
        }
