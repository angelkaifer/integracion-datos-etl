"""Puertos del dominio: lo que la aplicación necesita de fuera.

La infraestructura implementa ``Repositorio`` y ``MotorR``; el dominio no
sabe si debajo hay SQLite o Postgres, ni conoce el runtime de R.
"""

from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from .dominio import (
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


@runtime_checkable
class Repositorio(Protocol):
    """Persistencia completa de ETLMaster, con tipos del dominio."""

    # --- Proyectos ---

    def guardar_proyecto(self, proyecto: Proyecto) -> None:
        """Guarda un proyecto nuevo o actualizado.

        Args:
            proyecto: proyecto a guardar.
        """
        ...

    def listar_proyectos(self) -> list[Proyecto]:
        """Lista todos los proyectos.

        Returns:
            Proyectos guardados.
        """
        ...

    def obtener_proyecto(self, proyecto_id: str) -> Proyecto | None:
        """Busca un proyecto por id.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            El proyecto, o ``None`` si no existe.
        """
        ...

    def borrar_proyecto(self, proyecto_id: str) -> None:
        """Borra un proyecto y todo lo suyo en una transacción.

        Args:
            proyecto_id: identificador del proyecto.
        """
        ...

    # --- Fuentes ---

    def guardar_fuente(self, fuente: Fuente) -> None:
        """Guarda una fuente nueva o actualizada.

        Args:
            fuente: fuente a guardar.
        """
        ...

    def listar_fuentes(self, proyecto_id: str) -> list[Fuente]:
        """Lista las fuentes de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Fuentes del proyecto.
        """
        ...

    def obtener_fuente(self, fuente_id: str) -> Fuente | None:
        """Busca una fuente por id.

        Args:
            fuente_id: identificador de la fuente.

        Returns:
            La fuente, o ``None`` si no existe.
        """
        ...

    def borrar_fuente(self, fuente_id: str) -> None:
        """Borra una fuente con sus cargas y filas.

        Args:
            fuente_id: identificador de la fuente.
        """
        ...

    # --- Cargas ---

    def guardar_carga(self, carga: Carga, filas: list[dict]) -> None:
        """Guarda una carga con sus filas en bruto.

        Args:
            carga: carga a guardar.
            filas: filas tal cual llegaron, nombre→valor.
        """
        ...

    def listar_cargas(self, fuente_id: str) -> list[Carga]:
        """Lista el historial de cargas de una fuente.

        Args:
            fuente_id: identificador de la fuente.

        Returns:
            Cargas de la fuente.
        """
        ...

    def borrar_carga(self, carga_id: str) -> None:
        """Borra una carga del historial con sus filas (purga por retención).

        Args:
            carga_id: identificador de la carga.
        """
        ...

    def filas_de_carga(self, carga_id: str) -> list[dict]:
        """Filas en bruto de una carga, en orden.

        Args:
            carga_id: identificador de la carga.

        Returns:
            Filas nombre→valor tal cual llegaron.
        """
        ...

    def filas_de_carga_pagina(
        self, carga_id: str, limite: int, desde: int
    ) -> list[dict]:
        """Solo una página de filas de una carga, en su orden."""
        ...

    def ultima_carga(self, fuente_id: str) -> Carga | None:
        """Carga más reciente de una fuente.

        Args:
            fuente_id: identificador de la fuente.

        Returns:
            La última carga, o ``None`` si nunca se cargó.
        """
        ...

    # --- Flujo ---

    def guardar_flujo(
        self,
        proyecto_id: str,
        nodos: list[Nodo],
        conexiones: list[Conexion],
    ) -> None:
        """Sustituye atómicamente el flujo del lienzo de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.
            nodos: nodos del lienzo.
            conexiones: conexiones entre nodos.
        """
        ...

    def cargar_flujo(self, proyecto_id: str) -> tuple[list[Nodo], list[Conexion]]:
        """Carga el flujo del lienzo de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Nodos y conexiones guardados (listas vacías si no hay flujo).
        """
        ...

    # --- Salidas ---

    def guardar_salidas(self, proyecto_id: str, salidas: list[Salida]) -> None:
        """Sustituye las salidas guardadas de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.
            salidas: salidas con su esquema resultante.
        """
        ...

    def listar_salidas(self, proyecto_id: str) -> list[Salida]:
        """Lista las salidas guardadas de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Salidas del proyecto.
        """
        ...

    def obtener_salida(self, salida_id: str) -> Salida | None:
        """Busca una salida por id.

        Args:
            salida_id: identificador de la salida.

        Returns:
            La salida, o ``None`` si no existe.
        """
        ...

    # --- Informes ---

    def guardar_informe(self, informe: Informe) -> None:
        """Guarda un informe nuevo o actualizado.

        Args:
            informe: informe a guardar.
        """
        ...

    def listar_informes(self, proyecto_id: str) -> list[Informe]:
        """Lista los informes de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Informes del proyecto.
        """
        ...

    def borrar_informe(self, informe_id: str) -> None:
        """Borra un informe conservando el registro de sus copias.

        Args:
            informe_id: identificador del informe.
        """
        ...

    def guardar_copia(self, copia: CopiaInforme, datos: list[dict]) -> None:
        """Guarda una copia congelada de informe con sus datos.

        Args:
            copia: copia a guardar.
            datos: filas congeladas del informe, nombre→valor.
        """
        ...

    def listar_copias(self, informe_id: str) -> list[CopiaInforme]:
        """Lista las copias congeladas de un informe.

        Args:
            informe_id: identificador del informe.

        Returns:
            Copias del informe.
        """
        ...

    def listar_copias_con_datos(self, informe_id: str) -> list[tuple[CopiaInforme, list[dict]]]:
        """Lista las copias de un informe con sus filas congeladas.

        Args:
            informe_id: identificador del informe.

        Returns:
            Lista de (copia, filas congeladas) en orden de exportación.
        """
        ...

    def listar_copias_conservadas(self, proyecto_id: str) -> list[CopiaInforme]:
        """Lista copias conservadas tras eliminar su informe.

        Args:
            proyecto_id: identificador del proyecto.

        Returns:
            Copias conservadas como registro, con fecha y destino.
        """
        ...

    # --- Actividad ---

    def registrar_actividad(
        self, proyecto_id: str, texto: str, fecha: datetime,
        actor: Any = None,
    ) -> None:
        """Registra una actividad del proyecto, firmada (F7 G2).

        Args:
            proyecto_id: identificador del proyecto.
            texto: qué ha pasado, en lenguaje llano.
            fecha: cuándo pasó (UTC).
            actor: quién lo hizo; sin actor queda «sin registrar
                quién», como las líneas anteriores a F7.
        """
        ...

    def listar_actividad(self, proyecto_id: str, limite: int = 10) -> list[dict]:
        """Actividad reciente de un proyecto.

        Args:
            proyecto_id: identificador del proyecto.
            limite: cuántas actividades como máximo.

        Returns:
            Lista de ``{"fecha": ..., "texto": ..., actor...}``,
            de reciente a antigua.
        """
        ...

    # --- Registro con «quién» (F7 G2) ---

    def guardar_hecho_registro(self, hecho: dict) -> dict:
        """Apunta un hecho estructurado del registro y lo devuelve."""
        ...

    def listar_registro(
        self, proyecto_id: str | None = None,
        limite: int | None = None, desplazamiento: int = 0,
    ) -> list[dict]:
        """Hechos del registro, el último primero."""
        ...

    def contar_registro(self, proyecto_id: str | None = None) -> int:
        """Cuántos hechos hay en el registro (o en el proyecto)."""
        ...

    def fecha_mas_antigua_registro(
        self, proyecto_id: str | None = None,
    ) -> datetime | None:
        """Desde cuándo hay registro, o ``None`` si no hay hechos."""
        ...

    def purgar_registro(self, corte: datetime) -> int:
        """Poda hechos anteriores al corte y devuelve cuántos."""
        ...

    def borrar_hecho_registro(self, hecho_id: int) -> None:
        """Retira un hecho recién guardado (compensación)."""
        ...

    # --- Ejecuciones y resultados ---

    def guardar_ejecucion(self, ejecucion: Ejecucion, resultados: list[ResultadoPaso]) -> None:
        """Guarda una ejecución y sus resultados, con retención."""
        ...

    def listar_ejecuciones(self, proyecto_id: str, limite: int = 20) -> list[Ejecucion]:
        """Ejecuciones del proyecto, de la más reciente a la más antigua."""
        ...

    def ultima_ejecucion(self, proyecto_id: str) -> Ejecucion | None:
        """Última ejecución del proyecto, o ``None`` si nunca se ejecutó."""
        ...

    def listar_resultados_paso(
        self, proyecto_id: str, *, incluir_filas: bool = False
    ) -> list[ResultadoPaso]:
        """Resultados guardados del proyecto, del más reciente al antiguo."""
        ...

    def resultado_por_huella(
        self, proyecto_id: str, nodo_id: str, huella: str, *, incluir_filas: bool = True
    ) -> ResultadoPaso | None:
        """Resultado completado de un paso con esa huella exacta, o ``None``.

        Sin ``incluir_filas`` solo trae metadatos y conteos exactos.
        """
        ...

    def filas_de_resultado_pagina(
        self, resultado_id: str, limite: int
    ) -> list[dict]:
        """Solo las primeras filas buenas guardadas de un resultado.

        Para muestras acotadas (p. ej. candidatas a personal por
        forma, F8 G2): leer la muestra como muestra, sin cargar el
        resultado entero de 100.000 filas para mirar 200 valores.
        """
        ...

    def filas_de_resultado_muestra(
        self, resultado_id: str, indices: list[int]
    ) -> list[dict]:
        """Solo las filas buenas guardadas en esos índices (muestra G3)."""
        ...

    def iterar_filas_de_resultado(self, resultado_id: str):
        """Filas buenas guardadas en flujo, una a una (agregar G3)."""
        ...

    # --- Banco de construcción de resultados ---

    def guardar_banco(
        self, proyecto_id: str, piezas: list[PiezaBanco], cables: list[CableBanco]
    ) -> None:
        """Sustituye atómicamente el grafo del banco, en sitio si continúa."""
        ...

    def cargar_banco(self, proyecto_id: str) -> tuple[list[PiezaBanco], list[CableBanco]]:
        """Piezas y cables del banco de un proyecto."""
        ...

    def guardar_resultados_banco(self, resultados: list[ResultadoPiezaBanco]) -> None:
        """Guarda el último resultado de cada pieza ejecutada."""
        ...

    def listar_resultados_banco(self, proyecto_id: str) -> list[ResultadoPiezaBanco]:
        """Último resultado guardado de cada pieza del banco."""
        ...

    def guardar_componente_banco(self, componente: ComponenteBanco) -> None:
        """Guarda un componente propio reutilizable del banco."""
        ...

    def listar_componentes_banco(self, proyecto_id: str) -> list[ComponenteBanco]:
        """Componentes propios guardados en el proyecto."""
        ...

    def borrar_componente_banco(self, componente_id: str) -> None:
        """Borra un componente propio guardado."""
        ...

    def espacio_libre_bytes(self) -> int | None:
        """Bytes libres en el disco del almacén local, o ``None``."""
        ...

    def cerrar_ejecuciones_interrumpidas(
        self, fecha: datetime, excluir_ids: tuple[str, ...] = ()
    ) -> None:
        """Marca detenidas las ejecuciones que quedaron «ejecutando».

        Sin tocar las ejecuciones concretas (por su id) que este
        proceso está ejecutando ahora; una huérfana del mismo
        proyecto que una propia en curso sí se cierra.
        """
        ...

    def liberar_resultados(self, proyecto_id: str) -> int:
        """Borra los resultados guardados y devuelve los bytes liberados."""
        ...

    # --- Programación automática (0.10.55) ---

    def guardar_programacion(self, programacion: Programacion) -> None:
        """Guarda una programación, creándola o actualizándola en sitio."""
        ...

    def listar_programaciones(self, proyecto_id: str) -> list[Programacion]:
        """Programaciones de un proyecto, en orden de creación."""
        ...

    def listar_programaciones_ilegibles(
            self, proyecto_id: str) -> list[dict]:
        """Filas ilegibles de un proyecto, declaradas para borrarlas."""
        ...

    def listar_programaciones_activas(self) -> list[Programacion]:
        """Todas las programaciones activas, para revisar si toca alguna."""
        ...

    def borrar_programacion(self, programacion_id: str) -> None:
        """Borra una programación y su historial en cascada."""
        ...

    def guardar_ejecucion_programada(self, ejecucion: EjecucionProgramada) -> None:
        """Guarda una vez del historial, creándola o cerrándola en sitio."""
        ...

    def listar_ejecuciones_programadas(
        self, programacion_id: str, limite: int = 20
    ) -> list[EjecucionProgramada]:
        """Historial de una programación, de lo más reciente a lo antiguo."""
        ...

    # --- Marca persistente de personales (F7 G1, D1 A) ---

    def listar_marcas_personales_dashboard(
        self, proyecto_id: str,
    ) -> list[dict]:
        """Marcas de personales del proyecto, solo las suyas."""
        ...

    def guardar_marcas_personales_dashboard(
        self, proyecto_id: str, marcas: list[dict],
    ) -> list[dict]:
        """Guarda el lote de marcas entero, todo o nada."""
        ...

    # --- Asistente de protección por proyecto (F7 G6, D9 A) ---

    def obtener_proteccion_proyecto_dashboard(
        self, proyecto_id: str,
    ) -> dict | None:
        """Estado del asistente del proyecto, o None si no saltó."""
        ...

    def guardar_proteccion_proyecto_dashboard(
        self, proyecto_id: str, resultado: str,
        pasos_saltados: list[str], fecha: Any,
    ) -> dict:
        """Guarda terminado/saltado del asistente, una fila."""
        ...

    # --- Visita guiada por proyecto (F8 G5 correccion 2, P4) ---

    def obtener_guia_proyecto_dashboard(
        self, proyecto_id: str,
    ) -> dict | None:
        """Estado de la visita guiada del proyecto, o None si no saltó."""
        ...

    def guardar_guia_proyecto_dashboard(
        self, proyecto_id: str, resultado: str, fecha: Any,
    ) -> dict:
        """Guarda minimizada/terminada de la guía, una fila."""
        ...

    def cerrar_ejecuciones_programadas_interrumpidas(
        self, fecha: datetime, excluir_ids: tuple[str, ...] = ()
    ) -> None:
        """Cierra en llano las veces que quedaron «en curso» al cerrar.

        Sin tocar las veces que este proceso está ejecutando ahora.
        """
        ...


@runtime_checkable
class MotorR(Protocol):
    """R en tiempo de ejecución como proceso externo (``Rscript``).

    R es el lenguaje del banco de construcción, nunca imprescindible:
    el dashboard funciona perfecto sin R y, si R falta o falla, solo
    espera o falla esa pieza, con un mensaje en lenguaje llano.
    """

    def estado(self) -> dict:
        """Salud de R en lenguaje llano, con el arreglo si falta algo.

        Returns:
            Dict con ``disponible``, ``estado`` (``listo``,
            ``no_encontrado`` o ``faltan_paquetes``), ``mensaje``,
            ``version``, ``paquetes_faltantes``, ``arreglo``
            (``descargar_r``, ``instalar_paquetes`` o ``None``) y
            ``enlace_oficial``.
        """
        ...

    def analizar(
        self, tabla: Tabla, campo_grupo: str, campo_medida: str
    ) -> tuple[Tabla, tuple[str, ...]]:
        """Mediana por grupo y atípicos de una columna, calculados con R.

        Args:
            tabla: resultado actual de la salida.
            campo_grupo: columna por la que se agrupa.
            campo_medida: columna numérica que se resume por grupo.

        Returns:
            Tupla ``(tabla_resultado, avisos)`` con una fila por grupo.

        Raises:
            ValueError: si R no está disponible o el análisis falla, con
                el motivo en lenguaje llano.
        """
        ...

    def comparar_grupos(
        self,
        tabla: Tabla,
        columna_grupo: str,
        columna_valor: str,
        grupo_a: str,
        grupo_b: str,
    ) -> dict:
        """Contraste de dos grupos con R base (Welch, Mann-Whitney, Shapiro).

        Args:
            tabla: tabla que llega a la pieza «Comparar grupos».
            columna_grupo: columna que separa los grupos.
            columna_valor: columna numérica comparada.
            grupo_a: primer grupo (referencia).
            grupo_b: segundo grupo; la diferencia es B menos A.

        Returns:
            Dict con intervalo de confianza, valores p y Shapiro por
            grupo. Sin veredicto: el p no dice «real» ni «azar».

        Raises:
            ValueError: si R no está disponible o el contraste falla,
                con el motivo en lenguaje llano.
        """
        ...

    def contingencia(
        self,
        tabla: Tabla,
        columna_filas: str,
        columna_columnas: str,
        metodo: str,
        simular: bool,
        semilla: int,
    ) -> dict:
        """Valor p del cruce de dos columnas (chi-cuadrado o Fisher).

        Args:
            tabla: tabla que llega a la pieza «Tabla de contingencia».
            columna_filas: columna de las filas del cruce.
            columna_columnas: columna de las columnas del cruce.
            metodo: ``chi_cuadrado`` o ``fisher`` ya decidido.
            simular: True si el p se simula.
            semilla: semilla visible de la simulación.

        Returns:
            Dict con ``p_valor``.

        Raises:
            ValueError: si R falta o el contraste falla, en llano.
        """
        ...

    def correlacion(self, tabla: Tabla, columna_x: str, columna_y: str, metodo: str) -> dict:
        """Intervalo (Pearson) y valor p de la correlación con R base.

        El coeficiente y el n usado ya los calculó la pieza; Spearman
        no lleva intervalo porque R no lo da aquí.

        Raises:
            ValueError: si R falta o el contraste falla, en llano.
        """
        ...

    def regresion(
        self, tabla: Tabla, columna_respuesta: str, columnas_predictoras: list[str]
    ) -> dict:
        """Errores estándar, t y valores p de la regresión con ``lm``.

        Coeficientes, R² y residuos ya los calculó la pieza.

        Raises:
            ValueError: si R falta o el contraste falla, en llano.
        """
        ...

    def serie_temporal(self, valores: list[float], periodo: int, pasos: int) -> dict:
        """Intervalo de predicción del 95 % de la serie con R.

        Mismo modelo aditivo declarado de la pieza; la previsión
        puntual ya está calculada y no promete acierto.

        Raises:
            ValueError: si R falta o el contraste falla, en llano.
        """
        ...

    def ejecutar_codigo_banco(self, tabla: Tabla, codigo: str, semilla: int) -> dict:
        """Ejecuta el código R tocado de una pieza, con control estricto.

        Entra una tabla («datos») y sale una tabla o resultado
        («resultado»), sin archivos, red ni sistema; solo se llama
        cuando la persona pulsa ejecutar.

        Args:
            tabla: tabla que llega a la pieza.
            codigo: código R tocado por la persona.
            semilla: semilla visible para lo aleatorio.

        Returns:
            Dict ``{tabla, cifra}`` ya comprobado.

        Raises:
            ValueError: en llano si usa lo prohibido, falta R o falla.
        """
        ...

    def instalar_paquetes(self) -> dict:
        """Instala los paquetes de R que falten, con versiones fijadas.

        Returns:
            Dict con el estado tras instalar.

        Raises:
            ValueError: si R no está disponible o un paquete no se puede
                instalar, con el motivo en lenguaje llano.
        """
        ...
