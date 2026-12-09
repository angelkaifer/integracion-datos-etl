"""Servicio de sincronización genérico: normaliza, deduplica, valida y audita.

El motor ya no conoce clientes ni pedidos: trabaja sobre los registros
genéricos de la tabla destino que el usuario configuró en su proyecto.
Cada fuente trae sus rutas (a qué tabla van sus filas, con qué mapeo y
con qué filtro); cada registro se valida según los campos de su tabla,
se une por la clave que definió el usuario y se fusiona según la regla
elegida. Un error en una fila no impide importar las demás, y queda
registrado.
"""

from __future__ import annotations

import json
from pathlib import Path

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
from .fuentes import leer_registros
from .puertos import Repositorio, ruta_ejemplos


class Sincronizador:
    """Orquesta una sincronización genérica sobre un proyecto."""

    def __init__(self, repositorio: Repositorio) -> None:
        self._repo = repositorio

    def ejecutar_proyecto(
        self, proyecto: Proyecto, fuente_id: int | None = None
    ) -> list[Ejecucion]:
        """Ejecuta todas las fuentes del proyecto (o una sola).

        Devuelve una ejecución auditada por fuente, en el orden en que
        se añadieron. Es idempotente: reimportar no duplica nada.
        """
        fuentes = self._repo.listar_fuentes(proyecto.id)
        if fuente_id is not None:
            fuentes = [f for f in fuentes if f.id == fuente_id]
            if not fuentes:
                raise ValueError(f"fuente desconocida: {fuente_id}")
        return [self.ejecutar_fuente(proyecto, fuente) for fuente in fuentes]

    def ejecutar_fuente(self, proyecto: Proyecto, fuente: Fuente) -> Ejecucion:
        """Importa todos los registros de una fuente y audita el resultado."""
        ejecucion = Ejecucion(fuente=fuente.nombre, proyecto_id=proyecto.id)
        self._repo.guardar_ejecucion(ejecucion)
        contenido = self._repo.contenido_fuente(fuente.id)
        try:
            registros = leer_registros(contenido, fuente.formato)
        except (ValueError, TypeError) as error:
            ejecucion.leidos = 0
            ejecucion.errores = 1
            self._repo.guardar_error(
                ErrorImportacion(
                    fuente=fuente.nombre,
                    fila="",
                    motivo=f"no se pudo leer el archivo: {error}",
                    proyecto_id=proyecto.id,
                    ejecucion_id=ejecucion.id,
                )
            )
            ejecucion.cerrar()
            return self._repo.guardar_ejecucion(ejecucion)
        for registro in registros:
            self._procesar_registro(proyecto, fuente, registro, ejecucion)
        ejecucion.cerrar()
        return self._repo.guardar_ejecucion(ejecucion)

    def _procesar_registro(
        self, proyecto: Proyecto, fuente: Fuente, registro: dict, ejecucion: Ejecucion
    ) -> None:
        """Procesa un registro bruto por cada ruta que le corresponda."""
        ejecucion.leidos += 1
        rutas = [r for r in fuente.rutas if self._pasa_filtro(r, registro)]
        if not rutas:
            # La fila no iba a ninguna tabla (por ejemplo, el "tipo" no
            # coincide con ninguna ruta): se cuenta como leída, no como error.
            return
        for ruta in rutas:
            tabla = proyecto.tabla(ruta.tabla_id)
            self._importar_en_tabla(proyecto, fuente, tabla, ruta, registro, ejecucion)

    @staticmethod
    def _pasa_filtro(ruta: RutaFuente, registro: dict) -> bool:
        if ruta.filtro_columna is None:
            return True
        valor = registro.get(ruta.filtro_columna)
        return str(valor) == str(ruta.filtro_valor)

    def _importar_en_tabla(
        self,
        proyecto: Proyecto,
        fuente: Fuente,
        tabla: TablaDestino,
        ruta: RutaFuente,
        registro: dict,
        ejecucion: Ejecucion,
    ) -> None:
        bruto: dict = {}
        ignoradas: list[str] = []
        for columna, valor in registro.items():
            if columna in ruta.mapeo:
                bruto[ruta.mapeo[columna]] = valor
            elif columna not in ejecucion.columnas_ignoradas and columna not in ignoradas:
                ignoradas.append(columna)
        for columna in ignoradas:
            if columna not in ejecucion.columnas_ignoradas:
                ejecucion.columnas_ignoradas.append(columna)
        try:
            normalizado = tabla.validar_registro(bruto)
            clave = tabla.clave_de(normalizado)
        except (TypeError, ValueError) as error:
            ejecucion.errores += 1
            self._repo.guardar_error(
                ErrorImportacion(
                    fuente=fuente.nombre,
                    fila=json.dumps(registro, default=str, ensure_ascii=False),
                    motivo=str(error),
                    proyecto_id=proyecto.id,
                    ejecucion_id=ejecucion.id,
                )
            )
            return
        clave_dict = dict(zip(tabla.clave, clave))
        existente = self._repo.buscar_por_clave(proyecto.id, tabla, clave_dict)
        if existente is None:
            self._repo.insertar_registro(proyecto.id, tabla, normalizado)
            ejecucion.insertados += 1
            return
        fusionado, cambio, motivo = tabla.fusionar(existente, normalizado)
        if motivo is not None:
            ejecucion.conflictos += 1
            self._repo.guardar_conflicto(
                Conflicto(
                    tipo="clave_con_datos_distintos",
                    detalle=(
                        f"Tabla {tabla.nombre}: la clave "
                        + ", ".join(f"{c}={v}" for c, v in clave_dict.items())
                        + f" ya existe, pero {motivo}. "
                        "No se fusionó a ciegas: revisa cuál es el dato bueno."
                    ),
                    proyecto_id=proyecto.id,
                    ejecucion_id=ejecucion.id,
                )
            )
            return
        if cambio:
            self._repo.actualizar_registro(proyecto.id, tabla, existente["id"], fusionado)
            ejecucion.actualizados += 1
        else:
            ejecucion.duplicados += 1


def _mapeo_identidad(columnas: list[str]) -> dict[str, str]:
    """Mapeo columna -> campo con el mismo nombre (el caso más común)."""
    return {columna: columna for columna in columnas}


def sembrar_ejemplo(repositorio: Repositorio) -> Proyecto | None:
    """Crea el proyecto de ejemplo (clientes y pedidos) si no hay ninguno.

    Devuelve el proyecto creado, o None si ya había proyectos. Las
    fuentes se copian de examples/ y se guardan en la base, así el
    ejemplo funciona sin depender de los ficheros. Los informes de
    ejemplo recrean los informes antiguos: ventas por mes y canal, y
    clientes nuevos por mes.
    """
    if repositorio.listar_proyectos():
        return None
    clientes = TablaDestino(
        nombre="clientes",
        campos=[
            Campo(nombre="nombre", tipo="texto", obligatorio=True),
            Campo(nombre="email", tipo="texto", obligatorio=True, formato="email"),
            Campo(nombre="dni", tipo="texto", formato="dni"),
            Campo(nombre="telefono", tipo="texto"),
            Campo(nombre="fecha_alta", tipo="fecha"),
        ],
        clave=["email"],
        regla_fusion="rellenar_huecos",
    )
    pedidos = TablaDestino(
        nombre="pedidos",
        campos=[
            Campo(nombre="id_externo", tipo="texto", obligatorio=True),
            Campo(nombre="cliente_email", tipo="texto", obligatorio=True, formato="email"),
            Campo(nombre="fecha", tipo="fecha", obligatorio=True),
            Campo(nombre="importe", tipo="numero", obligatorio=True, minimo="0"),
            Campo(nombre="canal", tipo="texto"),
            Campo(nombre="estado", tipo="texto"),
        ],
        clave=["id_externo"],
        regla_fusion="rellenar_huecos",
    )
    proyecto = Proyecto(
        nombre="Clientes y pedidos (ejemplo)",
        descripcion=(
            "Proyecto de ejemplo: los clientes de clientes.csv, los pedidos "
            "de pedidos.json y la API simulada, unidos en dos tablas."
        ),
        tablas=[clientes, pedidos],
    )
    repositorio.crear_proyecto(proyecto)
    fuentes = [
        (
            "CSV de clientes",
            "csv",
            ruta_ejemplos("clientes.csv"),
            [
                RutaFuente(
                    tabla_id=clientes.id,
                    mapeo=_mapeo_identidad(["nombre", "email", "dni", "telefono", "fecha_alta"]),
                )
            ],
        ),
        (
            "JSON de pedidos",
            "json",
            ruta_ejemplos("pedidos.json"),
            [
                RutaFuente(
                    tabla_id=pedidos.id,
                    mapeo=_mapeo_identidad(
                        ["id_externo", "cliente_email", "fecha", "importe", "canal"]
                    ),
                )
            ],
        ),
        (
            "API simulada",
            "api",
            ruta_ejemplos("api_simulada.json"),
            [
                RutaFuente(
                    tabla_id=clientes.id,
                    mapeo=_mapeo_identidad(["nombre", "email", "dni", "telefono", "fecha_alta"]),
                    filtro_columna="tipo",
                    filtro_valor="cliente",
                ),
                RutaFuente(
                    tabla_id=pedidos.id,
                    mapeo=_mapeo_identidad(
                        ["id_externo", "cliente_email", "fecha", "importe", "canal"]
                    ),
                    filtro_columna="tipo",
                    filtro_valor="pedido",
                ),
            ],
        ),
    ]
    for nombre, formato, ruta, rutas in fuentes:
        contenido = Path(ruta).read_bytes()
        repositorio.guardar_fuente(
            Fuente(
                proyecto_id=proyecto.id,
                nombre=nombre,
                formato=formato,
                nombre_archivo=Path(ruta).name,
            ),
            contenido,
            rutas,
        )
    repositorio.guardar_informe(
        InformeGuardado(
            proyecto_id=proyecto.id,
            nombre="Ventas por mes y canal",
            tabla_id=pedidos.id,
            agrupar_por=["fecha", "canal"],
            medida="suma",
            campo_medida="importe",
        )
    )
    repositorio.guardar_informe(
        InformeGuardado(
            proyecto_id=proyecto.id,
            nombre="Clientes nuevos por mes",
            tabla_id=clientes.id,
            agrupar_por=["fecha_alta"],
            medida="recuento",
        )
    )
    return proyecto
