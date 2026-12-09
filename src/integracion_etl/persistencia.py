"""Persistencia con SQLAlchemy Core 2.0.

Dos niveles: las definiciones (proyectos, tablas destino, campos,
fuentes, mapeos e informes guardados) viven en tablas fijas de
metadatos; los datos de cada tabla destino van en una tabla real
propia, creada dinámicamente con los tipos que eligió el usuario.
Las mismas tablas sirven para SQLite (por defecto) y para Postgres:
solo cambia la URL. Los traductores convierten entre filas de BD y
objetos de dominio; el dominio nunca ve SQLAlchemy.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    create_engine,
    func,
    select,
    text,
)
from sqlalchemy.engine import Engine

from .dominio import (
    Campo,
    Conflicto,
    Ejecucion,
    ErrorImportacion,
    Fuente,
    InformeGuardado,
    Proyecto,
    RutaFuente,
    TablaDestino,
)

metadata = MetaData()

tabla_proyectos = Table(
    "etl_proyectos",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("nombre", String(200), nullable=False),
    Column("descripcion", Text, nullable=False, default=""),
)

tabla_tablas = Table(
    "etl_tablas",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("proyecto_id", Integer, ForeignKey("etl_proyectos.id"), nullable=False),
    Column("nombre", String(64), nullable=False),
    Column("clave_json", Text, nullable=False),
    Column("regla_fusion", String(20), nullable=False, default="rellenar_huecos"),
)

tabla_campos = Table(
    "etl_campos",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("tabla_id", Integer, ForeignKey("etl_tablas.id"), nullable=False),
    Column("nombre", String(64), nullable=False),
    Column("tipo", String(20), nullable=False),
    Column("obligatorio", Boolean, nullable=False, default=False),
    Column("formato", String(20), nullable=True),
    Column("minimo", String(40), nullable=True),
    Column("orden", Integer, nullable=False, default=0),
)

tabla_fuentes = Table(
    "etl_fuentes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("proyecto_id", Integer, ForeignKey("etl_proyectos.id"), nullable=False),
    Column("nombre", String(200), nullable=False),
    Column("formato", String(20), nullable=False),
    Column("nombre_archivo", String(200), nullable=False),
    Column("contenido", LargeBinary, nullable=False),
    Column("orden", Integer, nullable=False, default=0),
)

tabla_rutas = Table(
    "etl_rutas",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("fuente_id", Integer, ForeignKey("etl_fuentes.id"), nullable=False),
    Column("tabla_id", Integer, ForeignKey("etl_tablas.id"), nullable=False),
    Column("mapeo_json", Text, nullable=False),
    Column("filtro_columna", String(64), nullable=True),
    Column("filtro_valor", String(200), nullable=True),
)

tabla_informes = Table(
    "etl_informes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("proyecto_id", Integer, ForeignKey("etl_proyectos.id"), nullable=False),
    Column("nombre", String(200), nullable=False),
    Column("tabla_id", Integer, ForeignKey("etl_tablas.id"), nullable=False),
    Column("definicion_json", Text, nullable=False),
)

tabla_ejecuciones = Table(
    "etl_ejecuciones",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("proyecto_id", Integer, ForeignKey("etl_proyectos.id"), nullable=True),
    Column("fuente", String(200), nullable=False),
    Column("iniciada", DateTime, nullable=False),
    Column("terminada", DateTime, nullable=True),
    Column("leidos", Integer, nullable=False, default=0),
    Column("insertados", Integer, nullable=False, default=0),
    Column("actualizados", Integer, nullable=False, default=0),
    Column("duplicados", Integer, nullable=False, default=0),
    Column("errores", Integer, nullable=False, default=0),
    Column("conflictos", Integer, nullable=False, default=0),
)

tabla_conflictos = Table(
    "etl_conflictos",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("proyecto_id", Integer, ForeignKey("etl_proyectos.id"), nullable=True),
    Column("tipo", String(50), nullable=False),
    Column("detalle", Text, nullable=False),
    Column("ejecucion_id", Integer, ForeignKey("etl_ejecuciones.id"), nullable=True),
)

tabla_errores = Table(
    "etl_errores",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("proyecto_id", Integer, ForeignKey("etl_proyectos.id"), nullable=True),
    Column("fuente", String(200), nullable=False),
    Column("fila", Text, nullable=False),
    Column("motivo", Text, nullable=False),
    Column("ejecucion_id", Integer, ForeignKey("etl_ejecuciones.id"), nullable=True),
)


def crear_engine(database_url: str) -> Engine:
    """Crea el engine y las tablas de metadatos si no existen."""
    engine = create_engine(database_url)
    metadata.create_all(engine)
    return engine


def _nombre_tabla_datos(proyecto_id: int, tabla: TablaDestino) -> str:
    return f"datos_p{proyecto_id}_{tabla.nombre}"


# Tipo SQL de cada tipo de campo, para ALTER TABLE ADD COLUMN.
_TIPOS_SQL = {
    "texto": "VARCHAR",
    "numero": "NUMERIC(18, 4)",
    "fecha": "DATE",
    "booleano": "BOOLEAN",
}


def _columna_para_campo(campo: Campo) -> Column:
    if campo.tipo == "texto":
        return Column(campo.nombre, String, nullable=True)
    if campo.tipo == "numero":
        return Column(campo.nombre, Numeric(18, 4), nullable=True)
    if campo.tipo == "fecha":
        return Column(campo.nombre, Date, nullable=True)
    return Column(campo.nombre, Boolean, nullable=True)


def _tabla_desde_fila(fila: object, campos: list[Campo]) -> TablaDestino:
    return TablaDestino(
        id=fila.id,  # type: ignore[attr-defined]
        nombre=fila.nombre,  # type: ignore[attr-defined]
        campos=campos,
        clave=json.loads(fila.clave_json),  # type: ignore[attr-defined]
        regla_fusion=fila.regla_fusion,  # type: ignore[attr-defined]
    )


def _campo_desde_fila(fila: object) -> Campo:
    return Campo(
        nombre=fila.nombre,  # type: ignore[attr-defined]
        tipo=fila.tipo,  # type: ignore[attr-defined]
        obligatorio=bool(fila.obligatorio),  # type: ignore[attr-defined]
        formato=fila.formato,  # type: ignore[attr-defined]
        minimo=fila.minimo,  # type: ignore[attr-defined]
    )


def serializar_valor(valor: object) -> object:
    """Valor de un registro listo para JSON: fecha a ISO, número a texto."""
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        # Sin ceros de más y sin notación científica (100.00 -> "100").
        return format(valor.normalize(), "f")
    return valor


class RepositorioSql:
    """Repositorio SQLAlchemy Core (SQLite y Postgres con el mismo código)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._tablas_datos: dict[tuple[int, int], Table] = {}

    # -- Proyectos y tablas destino -------------------------------------

    def crear_proyecto(self, proyecto: Proyecto) -> Proyecto:
        """Guarda el proyecto con sus tablas y crea las tablas de datos."""
        with self._engine.begin() as conexion:
            resultado = conexion.execute(
                tabla_proyectos.insert().values(
                    nombre=proyecto.nombre, descripcion=proyecto.descripcion
                )
            )
            proyecto.id = resultado.inserted_primary_key[0]
            for tabla in proyecto.tablas:
                self._insertar_tabla(conexion, proyecto.id, tabla)
        for tabla in proyecto.tablas:
            self.asegurar_tabla_datos(proyecto.id, tabla)
        return proyecto

    def _insertar_tabla(self, conexion: object, proyecto_id: int, tabla: TablaDestino) -> None:
        resultado = conexion.execute(  # type: ignore[attr-defined]
            tabla_tablas.insert().values(
                proyecto_id=proyecto_id,
                nombre=tabla.nombre,
                clave_json=json.dumps(tabla.clave, ensure_ascii=False),
                regla_fusion=tabla.regla_fusion,
            )
        )
        tabla.id = resultado.inserted_primary_key[0]
        for orden, campo in enumerate(tabla.campos):
            conexion.execute(  # type: ignore[attr-defined]
                tabla_campos.insert().values(
                    tabla_id=tabla.id,
                    nombre=campo.nombre,
                    tipo=campo.tipo,
                    obligatorio=campo.obligatorio,
                    formato=campo.formato,
                    minimo=campo.minimo,
                    orden=orden,
                )
            )

    def agregar_tabla(self, proyecto_id: int, tabla: TablaDestino) -> TablaDestino:
        """Añade una tabla destino a un proyecto existente."""
        with self._engine.begin() as conexion:
            self._insertar_tabla(conexion, proyecto_id, tabla)
        self.asegurar_tabla_datos(proyecto_id, tabla)
        return tabla

    def actualizar_proyecto(
        self, proyecto_id: int, nombre: str, descripcion: str
    ) -> Proyecto | None:
        """Cambia el nombre y la descripción de un proyecto (sus tablas no se tocan)."""
        proyecto = Proyecto(nombre=nombre, descripcion=descripcion, id=proyecto_id)
        with self._engine.begin() as conexion:
            fila = conexion.execute(
                select(tabla_proyectos).where(tabla_proyectos.c.id == proyecto_id)
            ).first()
            if fila is None:
                return None
            conexion.execute(
                tabla_proyectos.update()
                .where(tabla_proyectos.c.id == proyecto_id)
                .values(nombre=proyecto.nombre, descripcion=proyecto.descripcion)
            )
        return self.obtener_proyecto(proyecto_id)

    def actualizar_tabla(self, proyecto_id: int, tabla_nueva: TablaDestino) -> dict:
        """Sustituye la definición de una tabla destino por la nueva.

        Cambia nombre, campos, clave y regla de fusión. La tabla física
        de datos se adapta: se renombra si cambió el nombre, se añaden
        columnas para los campos nuevos y se eliminan las de los campos
        que desaparecen (sus datos se pierden, y se avisa de cuántos
        valores había). Las rutas de mapeo que apuntaban a un campo
        eliminado pierden esa entrada; si una ruta se queda sin mapeo se
        borra, y si una fuente se queda sin rutas se borra también. Los
        informes guardados que usaban un campo eliminado se borran.
        Cambiar la clave no vuelve a deduplicar los datos ya cargados:
        solo afecta a las próximas ejecuciones. Devuelve la tabla
        actualizada y la lista de avisos de lo que se ha perdido.
        """
        proyecto = self.obtener_proyecto(proyecto_id)
        if proyecto is None:
            raise ValueError(f"Proyecto desconocido: {proyecto_id}")
        vieja = proyecto.tabla(tabla_nueva.id)  # ValueError si no existe
        if tabla_nueva.nombre != vieja.nombre and any(
            t.nombre == tabla_nueva.nombre for t in proyecto.tablas
        ):
            raise ValueError(f"Ya existe una tabla llamada {tabla_nueva.nombre!r} en este proyecto")
        nombres_viejos = [c.nombre for c in vieja.campos]
        nombres_nuevos = [c.nombre for c in tabla_nueva.campos]
        eliminados = [n for n in nombres_viejos if n not in nombres_nuevos]
        anadidos = [c for c in tabla_nueva.campos if c.nombre not in nombres_viejos]
        clave_cambiada = list(vieja.clave) != list(tabla_nueva.clave)
        self._tablas_datos.pop((proyecto_id, tabla_nueva.id), None)
        self.asegurar_tabla_datos(proyecto_id, vieja)
        # Cuántos valores se pierden por cada campo eliminado.
        perdidos: dict[str, int] = {}
        if eliminados:
            datos = self._tabla_datos(proyecto_id, vieja)
            with self._engine.connect() as conexion:
                for nombre in eliminados:
                    perdidos[nombre] = conexion.execute(
                        select(func.count()).select_from(datos).where(datos.c[nombre].is_not(None))
                    ).scalar_one()
        # Rutas e informes que tocan la tabla, para limpiarlos después.
        fuentes = self.listar_fuentes(proyecto_id)
        informes = self.listar_informes(proyecto_id)
        avisos: list[str] = []
        for nombre in eliminados:
            cantidad = perdidos.get(nombre, 0)
            avisos.append(
                f"El campo {nombre!r} se ha eliminado"
                + (f" y se han perdido {cantidad} valor(es)." if cantidad else ".")
            )
        if clave_cambiada:
            avisos.append(
                "La clave ha cambiado: los datos ya cargados no se vuelven a "
                "deduplicar solos; la nueva clave se aplica en las próximas ejecuciones."
            )
        fuentes_eliminadas: list[str] = []
        informes_eliminados: list[str] = []
        with self._engine.begin() as conexion:
            conexion.execute(
                tabla_tablas.update()
                .where(tabla_tablas.c.id == tabla_nueva.id)
                .values(
                    nombre=tabla_nueva.nombre,
                    clave_json=json.dumps(tabla_nueva.clave, ensure_ascii=False),
                    regla_fusion=tabla_nueva.regla_fusion,
                )
            )
            conexion.execute(tabla_campos.delete().where(tabla_campos.c.tabla_id == tabla_nueva.id))
            for orden, campo in enumerate(tabla_nueva.campos):
                conexion.execute(
                    tabla_campos.insert().values(
                        tabla_id=tabla_nueva.id,
                        nombre=campo.nombre,
                        tipo=campo.tipo,
                        obligatorio=campo.obligatorio,
                        formato=campo.formato,
                        minimo=campo.minimo,
                        orden=orden,
                    )
                )
            fisico_viejo = _nombre_tabla_datos(proyecto_id, vieja)
            fisico_nuevo = _nombre_tabla_datos(proyecto_id, tabla_nueva)
            if fisico_viejo != fisico_nuevo:
                conexion.execute(text(f'ALTER TABLE "{fisico_viejo}" RENAME TO "{fisico_nuevo}"'))
            for campo in anadidos:
                conexion.execute(
                    text(
                        f'ALTER TABLE "{fisico_nuevo}" ADD COLUMN '
                        f'"{campo.nombre}" {_TIPOS_SQL[campo.tipo]}'
                    )
                )
            for nombre in eliminados:
                conexion.execute(text(f'ALTER TABLE "{fisico_nuevo}" DROP COLUMN "{nombre}"'))
            # Rutas: quitar del mapeo los campos eliminados; borrar la
            # ruta si se queda vacía y la fuente si se queda sin rutas.
            for fuente in fuentes:
                rutas_restantes = 0
                for ruta in fuente.rutas:
                    if ruta.tabla_id != tabla_nueva.id:
                        rutas_restantes += 1
                        continue
                    nuevo_mapeo = {
                        col: dest for col, dest in ruta.mapeo.items() if dest not in eliminados
                    }
                    if not nuevo_mapeo:
                        conexion.execute(tabla_rutas.delete().where(tabla_rutas.c.id == ruta.id))
                    else:
                        rutas_restantes += 1
                        conexion.execute(
                            tabla_rutas.update()
                            .where(tabla_rutas.c.id == ruta.id)
                            .values(mapeo_json=json.dumps(nuevo_mapeo, ensure_ascii=False))
                        )
                if not rutas_restantes and fuente.rutas:
                    conexion.execute(tabla_fuentes.delete().where(tabla_fuentes.c.id == fuente.id))
                    fuentes_eliminadas.append(fuente.nombre)
            # Informes que usaban un campo eliminado: ya no se pueden ejecutar.
            for informe in informes:
                if informe.tabla_id != tabla_nueva.id:
                    continue
                toca_campo = (
                    any(c in eliminados for c in informe.agrupar_por)
                    or informe.campo_medida in eliminados
                    or any(f.get("campo") in eliminados for f in informe.filtros)
                )
                if toca_campo:
                    conexion.execute(
                        tabla_informes.delete().where(tabla_informes.c.id == informe.id)
                    )
                    informes_eliminados.append(informe.nombre)
        for nombre in fuentes_eliminadas:
            avisos.append(
                f"La fuente {nombre!r} se ha borrado porque ya no alimentaba ninguna tabla."
            )
        for nombre in informes_eliminados:
            avisos.append(
                f"El informe guardado {nombre!r} se ha borrado porque usaba un campo eliminado."
            )
        # La caché apuntaba a la tabla física vieja: refrescarla con la nueva.
        self._tablas_datos.pop((proyecto_id, tabla_nueva.id), None)
        self.asegurar_tabla_datos(proyecto_id, tabla_nueva)
        return {
            "tabla": tabla_nueva,
            "avisos": avisos,
            "campos_eliminados": eliminados,
            "fuentes_eliminadas": fuentes_eliminadas,
            "informes_eliminados": informes_eliminados,
        }

    def eliminar_tabla(self, proyecto_id: int, tabla_id: int) -> bool:
        """Borra una tabla destino con sus datos, sus mapeos y sus informes.

        Las rutas que la alimentaban se borran; si una fuente se queda
        sin rutas se borra también. El historial de ejecuciones del
        proyecto (ejecuciones, conflictos y errores) se conserva.
        Devuelve False si el proyecto o la tabla no existen.
        """
        proyecto = self.obtener_proyecto(proyecto_id)
        if proyecto is None:
            return False
        try:
            tabla = proyecto.tabla(tabla_id)
        except ValueError:
            return False
        with self._engine.begin() as conexion:
            datos = self._tabla_datos(proyecto_id, tabla)
            datos.drop(conexion, checkfirst=True)
            self._tablas_datos.pop((proyecto_id, tabla_id), None)
            fuentes_afectadas = {
                r.fuente_id
                for r in conexion.execute(
                    select(tabla_rutas.c.fuente_id).where(tabla_rutas.c.tabla_id == tabla_id)
                ).all()
            }
            conexion.execute(tabla_rutas.delete().where(tabla_rutas.c.tabla_id == tabla_id))
            for fuente_id in fuentes_afectadas:
                quedan = conexion.execute(
                    select(tabla_rutas.c.id).where(tabla_rutas.c.fuente_id == fuente_id)
                ).first()
                if quedan is None:
                    conexion.execute(tabla_fuentes.delete().where(tabla_fuentes.c.id == fuente_id))
            conexion.execute(tabla_informes.delete().where(tabla_informes.c.tabla_id == tabla_id))
            conexion.execute(tabla_campos.delete().where(tabla_campos.c.tabla_id == tabla_id))
            conexion.execute(tabla_tablas.delete().where(tabla_tablas.c.id == tabla_id))
        return True

    def listar_proyectos(self) -> list[Proyecto]:
        with self._engine.connect() as conexion:
            proyectos = []
            for fila in conexion.execute(select(tabla_proyectos)).all():
                proyectos.append(
                    Proyecto(
                        id=fila.id,
                        nombre=fila.nombre,
                        descripcion=fila.descripcion,
                        tablas=self._listar_tablas(conexion, fila.id),
                    )
                )
            return proyectos

    def obtener_proyecto(self, proyecto_id: int) -> Proyecto | None:
        with self._engine.connect() as conexion:
            fila = conexion.execute(
                select(tabla_proyectos).where(tabla_proyectos.c.id == proyecto_id)
            ).first()
            if fila is None:
                return None
            return Proyecto(
                id=fila.id,
                nombre=fila.nombre,
                descripcion=fila.descripcion,
                tablas=self._listar_tablas(conexion, fila.id),
            )

    def _listar_tablas(self, conexion: object, proyecto_id: int) -> list[TablaDestino]:
        tablas = []
        for fila in conexion.execute(  # type: ignore[attr-defined]
            select(tabla_tablas)
            .where(tabla_tablas.c.proyecto_id == proyecto_id)
            .order_by(tabla_tablas.c.id)
        ).all():
            campos = [
                _campo_desde_fila(f)
                for f in conexion.execute(  # type: ignore[attr-defined]
                    select(tabla_campos)
                    .where(tabla_campos.c.tabla_id == fila.id)
                    .order_by(tabla_campos.c.orden)
                ).all()
            ]
            tablas.append(_tabla_desde_fila(fila, campos))
        return tablas

    def eliminar_proyecto(self, proyecto_id: int) -> None:
        """Borra un proyecto: sus tablas de datos y todos sus metadatos."""
        proyecto = self.obtener_proyecto(proyecto_id)
        with self._engine.begin() as conexion:
            if proyecto is not None:
                for tabla in proyecto.tablas:
                    datos = self._tabla_datos(proyecto_id, tabla)
                    datos.drop(conexion, checkfirst=True)
                    self._tablas_datos.pop((proyecto_id, tabla.id), None)
            for tabla_meta, columna in [
                (tabla_errores, tabla_errores.c.proyecto_id),
                (tabla_conflictos, tabla_conflictos.c.proyecto_id),
                (tabla_ejecuciones, tabla_ejecuciones.c.proyecto_id),
                (tabla_informes, tabla_informes.c.proyecto_id),
            ]:
                conexion.execute(tabla_meta.delete().where(columna == proyecto_id))  # type: ignore[attr-defined]
            for fuente in self.listar_fuentes(proyecto_id):
                conexion.execute(  # type: ignore[attr-defined]
                    tabla_rutas.delete().where(tabla_rutas.c.fuente_id == fuente.id)
                )
            conexion.execute(  # type: ignore[attr-defined]
                tabla_fuentes.delete().where(tabla_fuentes.c.proyecto_id == proyecto_id)
            )
            if proyecto is not None:
                for tabla in proyecto.tablas:
                    conexion.execute(  # type: ignore[attr-defined]
                        tabla_campos.delete().where(tabla_campos.c.tabla_id == tabla.id)
                    )
            conexion.execute(  # type: ignore[attr-defined]
                tabla_tablas.delete().where(tabla_tablas.c.proyecto_id == proyecto_id)
            )
            conexion.execute(  # type: ignore[attr-defined]
                tabla_proyectos.delete().where(tabla_proyectos.c.id == proyecto_id)
            )

    # -- Tablas de datos (dinámicas) -------------------------------------

    def asegurar_tabla_datos(self, proyecto_id: int, tabla: TablaDestino) -> Table:
        """Crea la tabla física de datos si no existe y la devuelve."""
        clave_cache = (proyecto_id, tabla.id)
        if clave_cache in self._tablas_datos:
            return self._tablas_datos[clave_cache]
        datos = self._tabla_datos(proyecto_id, tabla)
        datos.create(self._engine, checkfirst=True)
        self._tablas_datos[clave_cache] = datos
        return datos

    def _tabla_datos(self, proyecto_id: int, tabla: TablaDestino) -> Table:
        nombre = _nombre_tabla_datos(proyecto_id, tabla)
        columnas = [Column("id", Integer, primary_key=True)]
        columnas.extend(_columna_para_campo(campo) for campo in tabla.campos)
        return Table(nombre, MetaData(), *columnas)

    def buscar_por_clave(self, proyecto_id: int, tabla: TablaDestino, clave: dict) -> dict | None:
        """Fila con esa clave, o None. La clave es campo -> valor."""
        datos = self.asegurar_tabla_datos(proyecto_id, tabla)
        with self._engine.connect() as conexion:
            consulta = select(datos)
            for nombre, valor in clave.items():
                consulta = consulta.where(datos.c[nombre] == valor)
            fila = conexion.execute(consulta).first()
            return None if fila is None else self._fila_a_registro(tabla, fila)

    def insertar_registro(self, proyecto_id: int, tabla: TablaDestino, registro: dict) -> int:
        """Inserta un registro validado y devuelve su id interno."""
        datos = self.asegurar_tabla_datos(proyecto_id, tabla)
        valores = {campo.nombre: registro.get(campo.nombre) for campo in tabla.campos}
        with self._engine.begin() as conexion:
            resultado = conexion.execute(datos.insert().values(**valores))
            return resultado.inserted_primary_key[0]

    def actualizar_registro(
        self, proyecto_id: int, tabla: TablaDestino, registro_id: int, registro: dict
    ) -> None:
        """Sobrescribe una fila con el registro fusionado."""
        datos = self.asegurar_tabla_datos(proyecto_id, tabla)
        valores = {campo.nombre: registro.get(campo.nombre) for campo in tabla.campos}
        with self._engine.begin() as conexion:
            conexion.execute(datos.update().where(datos.c.id == registro_id).values(**valores))

    def listar_registros(self, proyecto_id: int, tabla: TablaDestino) -> list[dict]:
        """Todos los registros de una tabla destino, con su id interno."""
        datos = self.asegurar_tabla_datos(proyecto_id, tabla)
        with self._engine.connect() as conexion:
            return [
                self._fila_a_registro(tabla, fila)
                for fila in conexion.execute(select(datos).order_by(datos.c.id)).all()
            ]

    def contar_registros(self, proyecto_id: int, tabla: TablaDestino) -> int:
        return len(self.listar_registros(proyecto_id, tabla))

    def _fila_a_registro(self, tabla: TablaDestino, fila: object) -> dict:
        registro: dict = {"id": fila.id}  # type: ignore[attr-defined]
        for campo in tabla.campos:
            registro[campo.nombre] = getattr(fila, campo.nombre)
        return registro

    # -- Fuentes ----------------------------------------------------------

    def guardar_fuente(
        self, fuente: Fuente, contenido: bytes, rutas: list[RutaFuente] | None = None
    ) -> Fuente:
        """Guarda una fuente con su contenido y sus rutas de mapeo."""
        rutas = rutas if rutas is not None else fuente.rutas
        with self._engine.begin() as conexion:
            orden = len(self.listar_fuentes(fuente.proyecto_id))
            resultado = conexion.execute(
                tabla_fuentes.insert().values(
                    proyecto_id=fuente.proyecto_id,
                    nombre=fuente.nombre,
                    formato=fuente.formato,
                    nombre_archivo=fuente.nombre_archivo,
                    contenido=contenido,
                    orden=orden,
                )
            )
            fuente.id = resultado.inserted_primary_key[0]
            for ruta in rutas:
                self._insertar_ruta(conexion, fuente.id, ruta)
        fuente.rutas = rutas
        return fuente

    def _insertar_ruta(self, conexion: object, fuente_id: int, ruta: RutaFuente) -> None:
        resultado = conexion.execute(  # type: ignore[attr-defined]
            tabla_rutas.insert().values(
                fuente_id=fuente_id,
                tabla_id=ruta.tabla_id,
                mapeo_json=json.dumps(ruta.mapeo, ensure_ascii=False),
                filtro_columna=ruta.filtro_columna,
                filtro_valor=ruta.filtro_valor,
            )
        )
        ruta.id = resultado.inserted_primary_key[0]

    def actualizar_rutas_fuente(self, fuente_id: int, rutas: list[RutaFuente]) -> None:
        """Sustituye las rutas (mapeos) de una fuente por las nuevas."""
        with self._engine.begin() as conexion:
            conexion.execute(  # type: ignore[attr-defined]
                tabla_rutas.delete().where(tabla_rutas.c.fuente_id == fuente_id)
            )
            for ruta in rutas:
                self._insertar_ruta(conexion, fuente_id, ruta)

    def listar_fuentes(self, proyecto_id: int) -> list[Fuente]:
        with self._engine.connect() as conexion:
            fuentes = []
            for fila in conexion.execute(
                select(tabla_fuentes)
                .where(tabla_fuentes.c.proyecto_id == proyecto_id)
                .order_by(tabla_fuentes.c.orden)
            ).all():
                rutas = [
                    RutaFuente(
                        id=r.id,
                        tabla_id=r.tabla_id,
                        mapeo=json.loads(r.mapeo_json),
                        filtro_columna=r.filtro_columna,
                        filtro_valor=r.filtro_valor,
                    )
                    for r in conexion.execute(
                        select(tabla_rutas).where(tabla_rutas.c.fuente_id == fila.id)
                    ).all()
                ]
                fuentes.append(
                    Fuente(
                        id=fila.id,
                        proyecto_id=fila.proyecto_id,
                        nombre=fila.nombre,
                        formato=fila.formato,
                        nombre_archivo=fila.nombre_archivo,
                        rutas=rutas,
                    )
                )
            return fuentes

    def obtener_fuente(self, fuente_id: int) -> Fuente | None:
        with self._engine.connect() as conexion:
            fila = conexion.execute(
                select(tabla_fuentes).where(tabla_fuentes.c.id == fuente_id)
            ).first()
            if fila is None:
                return None
            rutas = [
                RutaFuente(
                    id=r.id,
                    tabla_id=r.tabla_id,
                    mapeo=json.loads(r.mapeo_json),
                    filtro_columna=r.filtro_columna,
                    filtro_valor=r.filtro_valor,
                )
                for r in conexion.execute(
                    select(tabla_rutas).where(tabla_rutas.c.fuente_id == fila.id)
                ).all()
            ]
            return Fuente(
                id=fila.id,
                proyecto_id=fila.proyecto_id,
                nombre=fila.nombre,
                formato=fila.formato,
                nombre_archivo=fila.nombre_archivo,
                rutas=rutas,
            )

    def contenido_fuente(self, fuente_id: int) -> bytes:
        """Bytes del archivo subido de una fuente."""
        with self._engine.connect() as conexion:
            fila = conexion.execute(
                select(tabla_fuentes.c.contenido).where(tabla_fuentes.c.id == fuente_id)
            ).first()
            if fila is None:
                raise ValueError(f"fuente desconocida: {fuente_id}")
            return bytes(fila[0])

    def eliminar_fuente(self, fuente_id: int) -> None:
        with self._engine.begin() as conexion:
            conexion.execute(  # type: ignore[attr-defined]
                tabla_rutas.delete().where(tabla_rutas.c.fuente_id == fuente_id)
            )
            conexion.execute(  # type: ignore[attr-defined]
                tabla_fuentes.delete().where(tabla_fuentes.c.id == fuente_id)
            )

    # -- Informes guardados ------------------------------------------------

    def guardar_informe(self, informe: InformeGuardado) -> InformeGuardado:
        with self._engine.begin() as conexion:
            resultado = conexion.execute(
                tabla_informes.insert().values(
                    proyecto_id=informe.proyecto_id,
                    nombre=informe.nombre,
                    tabla_id=informe.tabla_id,
                    definicion_json=json.dumps(
                        {
                            "agrupar_por": informe.agrupar_por,
                            "medida": informe.medida,
                            "campo_medida": informe.campo_medida,
                            "filtros": informe.filtros,
                        },
                        ensure_ascii=False,
                    ),
                )
            )
            informe.id = resultado.inserted_primary_key[0]
        return informe

    def listar_informes(self, proyecto_id: int) -> list[InformeGuardado]:
        with self._engine.connect() as conexion:
            informes = []
            for fila in conexion.execute(
                select(tabla_informes).where(tabla_informes.c.proyecto_id == proyecto_id)
            ).all():
                definicion = json.loads(fila.definicion_json)
                informes.append(
                    InformeGuardado(
                        id=fila.id,
                        proyecto_id=fila.proyecto_id,
                        nombre=fila.nombre,
                        tabla_id=fila.tabla_id,
                        agrupar_por=definicion.get("agrupar_por", []),
                        medida=definicion.get("medida", "recuento"),
                        campo_medida=definicion.get("campo_medida"),
                        filtros=definicion.get("filtros", []),
                    )
                )
            return informes

    def obtener_informe(self, informe_id: int) -> InformeGuardado | None:
        with self._engine.connect() as conexion:
            fila = conexion.execute(
                select(tabla_informes).where(tabla_informes.c.id == informe_id)
            ).first()
            if fila is None:
                return None
            definicion = json.loads(fila.definicion_json)
            return InformeGuardado(
                id=fila.id,
                proyecto_id=fila.proyecto_id,
                nombre=fila.nombre,
                tabla_id=fila.tabla_id,
                agrupar_por=definicion.get("agrupar_por", []),
                medida=definicion.get("medida", "recuento"),
                campo_medida=definicion.get("campo_medida"),
                filtros=definicion.get("filtros", []),
            )

    def eliminar_informe(self, informe_id: int) -> None:
        with self._engine.begin() as conexion:
            conexion.execute(  # type: ignore[attr-defined]
                tabla_informes.delete().where(tabla_informes.c.id == informe_id)
            )

    # -- Auditoría ----------------------------------------------------------

    def guardar_ejecucion(self, ejecucion: Ejecucion) -> Ejecucion:
        with self._engine.begin() as conexion:
            if ejecucion.id is None:
                resultado = conexion.execute(
                    tabla_ejecuciones.insert().values(
                        proyecto_id=ejecucion.proyecto_id,
                        fuente=ejecucion.fuente,
                        iniciada=ejecucion.iniciada,
                        terminada=ejecucion.terminada,
                        leidos=ejecucion.leidos,
                        insertados=ejecucion.insertados,
                        actualizados=ejecucion.actualizados,
                        duplicados=ejecucion.duplicados,
                        errores=ejecucion.errores,
                        conflictos=ejecucion.conflictos,
                    )
                )
                ejecucion.id = resultado.inserted_primary_key[0]
            else:
                conexion.execute(
                    tabla_ejecuciones.update()
                    .where(tabla_ejecuciones.c.id == ejecucion.id)
                    .values(
                        terminada=ejecucion.terminada,
                        leidos=ejecucion.leidos,
                        insertados=ejecucion.insertados,
                        actualizados=ejecucion.actualizados,
                        duplicados=ejecucion.duplicados,
                        errores=ejecucion.errores,
                        conflictos=ejecucion.conflictos,
                    )
                )
            return ejecucion

    def listar_ejecuciones(self, proyecto_id: int | None = None) -> list[Ejecucion]:
        with self._engine.connect() as conexion:
            consulta = select(tabla_ejecuciones).order_by(tabla_ejecuciones.c.id)
            if proyecto_id is not None:
                consulta = consulta.where(tabla_ejecuciones.c.proyecto_id == proyecto_id)
            return [
                Ejecucion(
                    id=f.id,
                    fuente=f.fuente,
                    proyecto_id=f.proyecto_id,
                    iniciada=f.iniciada,
                    terminada=f.terminada,
                    leidos=f.leidos,
                    insertados=f.insertados,
                    actualizados=f.actualizados,
                    duplicados=f.duplicados,
                    errores=f.errores,
                    conflictos=f.conflictos,
                )
                for f in conexion.execute(consulta).all()
            ]

    def guardar_conflicto(self, conflicto: Conflicto) -> Conflicto:
        with self._engine.begin() as conexion:
            resultado = conexion.execute(
                tabla_conflictos.insert().values(
                    proyecto_id=conflicto.proyecto_id,
                    tipo=conflicto.tipo,
                    detalle=conflicto.detalle,
                    ejecucion_id=conflicto.ejecucion_id,
                )
            )
            conflicto.id = resultado.inserted_primary_key[0]
            return conflicto

    def listar_conflictos(self, proyecto_id: int | None = None) -> list[Conflicto]:
        with self._engine.connect() as conexion:
            consulta = select(tabla_conflictos).order_by(tabla_conflictos.c.id)
            if proyecto_id is not None:
                consulta = consulta.where(tabla_conflictos.c.proyecto_id == proyecto_id)
            return [
                Conflicto(
                    id=f.id,
                    tipo=f.tipo,
                    detalle=f.detalle,
                    proyecto_id=f.proyecto_id,
                    ejecucion_id=f.ejecucion_id,
                )
                for f in conexion.execute(consulta).all()
            ]

    def guardar_error(self, error: ErrorImportacion) -> ErrorImportacion:
        with self._engine.begin() as conexion:
            resultado = conexion.execute(
                tabla_errores.insert().values(
                    proyecto_id=error.proyecto_id,
                    fuente=error.fuente,
                    fila=error.fila,
                    motivo=error.motivo,
                    ejecucion_id=error.ejecucion_id,
                )
            )
            error.id = resultado.inserted_primary_key[0]
            return error

    def listar_errores(self, proyecto_id: int | None = None) -> list[ErrorImportacion]:
        with self._engine.connect() as conexion:
            consulta = select(tabla_errores).order_by(tabla_errores.c.id)
            if proyecto_id is not None:
                consulta = consulta.where(tabla_errores.c.proyecto_id == proyecto_id)
            return [
                ErrorImportacion(
                    id=f.id,
                    fuente=f.fuente,
                    fila=f.fila,
                    motivo=f.motivo,
                    proyecto_id=f.proyecto_id,
                    ejecucion_id=f.ejecucion_id,
                )
                for f in conexion.execute(consulta).all()
            ]
