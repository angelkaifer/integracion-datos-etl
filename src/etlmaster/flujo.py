"""Validación y ejecución del flujo del lienzo (nodos y conexiones).

Ejecutar es explícito: este módulo solo calcula cuando la aplicación se
lo pide (muestra para preparar o ejecución completa), informa del
progreso paso a paso y se detiene entre pasos si se le pide. Un paso que
falla no contamina las demás ramas: su resultado lleva estado ``error``
y los pasos que dependen de él quedan ``omitido``, nunca con datos
inventados.
"""

import time
from collections.abc import Callable

from .dominio import Conexion, Nodo
from .nodos import (
    FilaError,
    ResultadoAccion,
    accion_por_id,
    apilar_con_apartadas,
    cambiar_tipo_con_rescate,
    ejecutar_accion,
    existe_accion,
    particionar,
)
from .tipos import Columna, Tabla


class ResultadoNodo(ResultadoAccion):
    """Resultado de un nodo: el de la acción más sus columnas y su id."""

    def __init__(
        self,
        tabla: Tabla,
        filas_error: tuple[FilaError, ...] = (),
        avisos: tuple[str, ...] = (),
        descartadas: int = 0,
        nodo_id: str | None = None,
        errores_previos: int = 0,
        estado: str = "completado",
        motivo: str = "",
        filas_entrada: int = 0,
        duracion_ms: int = 0,
        reutilizado: bool = False,
        filas_salida_guardadas: int | None = None,
        filas_error_guardadas: int | None = None,
    ) -> None:
        """Crea el resultado del nodo.

        Args:
            tabla: tabla de la salida correcta.
            filas_error: filas de la salida de error.
            avisos: avisos en lenguaje llano.
            descartadas: filas descartadas a propósito.
            nodo_id: nodo que produjo el resultado.
            errores_previos: filas apartadas en la salida de error de
                nodos anteriores que no han llegado hasta aquí.
            estado: completado, error, omitido o sin_conectar.
            motivo: explicación llana si no se completó.
            filas_entrada: filas que entraron en el nodo.
            duracion_ms: tiempo del nodo en milisegundos.
            reutilizado: si viene de un resultado vigente ya guardado.
            filas_salida_guardadas: conteo exacto de filas buenas cuando
                el resultado reutilizado se cargó sin sus filas (0.9.8:
                nadie aguas abajo las necesita y leer 100.000 por paso
                era el cuello al re-ejecutar sin cambios).
            filas_error_guardadas: conteo exacto de filas de error en
                ese mismo caso.
        """
        super().__init__(tabla, filas_error, avisos, descartadas)
        self._filas_salida_guardadas = filas_salida_guardadas
        self._filas_error_guardadas = filas_error_guardadas
        self._nodo_id = nodo_id
        self._errores_previos = errores_previos
        self._estado = estado
        self._motivo = motivo
        self._filas_entrada = filas_entrada
        self._duracion_ms = duracion_ms
        self._reutilizado = reutilizado

    @property
    def errores_previos(self) -> int:
        """Filas apartadas en error antes de llegar a este nodo."""
        return self._errores_previos

    @property
    def nodo_id(self) -> str | None:
        """Nodo que produjo el resultado."""
        return self._nodo_id

    @property
    def estado(self) -> str:
        """Estado del nodo: completado, error, omitido o sin_conectar."""
        return self._estado

    @property
    def motivo(self) -> str:
        """Motivo llano si el nodo no se completó."""
        return self._motivo

    @property
    def filas_entrada(self) -> int:
        """Filas que entraron en el nodo."""
        return self._filas_entrada

    @property
    def duracion_ms(self) -> int:
        """Tiempo del nodo en milisegundos."""
        return self._duracion_ms

    @property
    def reutilizado(self) -> bool:
        """Si el resultado viene de uno vigente ya guardado."""
        return self._reutilizado

    @property
    def num_filas_salida(self) -> int:
        """Filas buenas exactas, cargadas o solo contadas."""
        if self._filas_salida_guardadas is not None:
            return self._filas_salida_guardadas
        return len(self._tabla.filas)

    @property
    def num_filas_error(self) -> int:
        """Filas de error exactas, cargadas o solo contadas."""
        if self._filas_error_guardadas is not None:
            return self._filas_error_guardadas
        return len(self._filas_error)

    @property
    def columnas(self) -> tuple[Columna, ...]:
        """Columnas de la tabla resultante."""
        return self._tabla.columnas

    @classmethod
    def desde_resultado(
        cls,
        resultado: ResultadoAccion,
        nodo_id: str,
        errores_previos: int = 0,
        filas_entrada: int = 0,
        duracion_ms: int = 0,
    ) -> "ResultadoNodo":
        """Envuelve el resultado de una acción como resultado de nodo.

        Args:
            resultado: resultado de la acción.
            nodo_id: nodo que lo produjo.

        Returns:
            El resultado de nodo equivalente.
        """
        return cls(
            resultado.tabla,
            resultado.filas_error,
            resultado.avisos,
            resultado.descartadas,
            nodo_id,
            errores_previos,
            filas_entrada=filas_entrada,
            duracion_ms=duracion_ms,
        )


def _entradas_admitidas(nodo: Nodo) -> int:
    """Cuántas entradas admite un nodo según su tipo y acción."""
    if nodo.tipo == "fuente":
        return 0
    if nodo.tipo == "salida":
        return 1
    accion = accion_por_id(nodo.accion or "")
    # Apilar varias tablas de una vez (12 meses no son 11 nodos):
    # el catálogo dice el máximo, con 2 como mínimo para trabajar.
    return int(accion.get("max_entradas") or accion["num_entradas"])


def _entradas_minimas(nodo: Nodo) -> int:
    """Entradas imprescindibles para que el nodo pueda trabajar."""
    if nodo.tipo in ("fuente", "salida"):
        return _entradas_admitidas(nodo)
    return int(accion_por_id(nodo.accion or "")["num_entradas"])


def validar_flujo(nodos: list[Nodo], conexiones: list[Conexion]) -> None:
    """Comprueba que el flujo del lienzo es coherente.

    Args:
        nodos: nodos del lienzo.
        conexiones: conexiones entre nodos.

    Raises:
        ValueError: en lenguaje llano si hay ids repetidos, una acción
            desconocida, una conexión a un nodo que no existe, una
            autoconexión, un ciclo, más entradas de las que admite la acción,
            dos conexiones al mismo puerto, una salida con más de una entrada
            o con el nombre vacío o repetido entre salidas, o un nodo fuente
            sin fuente.
    """
    por_id: dict[str, Nodo] = {}
    for nodo in nodos:
        if nodo.id in por_id:
            raise ValueError(f"Hay dos nodos con el mismo identificador: «{nodo.id}».")
        por_id[nodo.id] = nodo
    ids_conexion: set[str] = set()
    for conexion in conexiones:
        if conexion.id in ids_conexion:
            raise ValueError(f"Hay dos conexiones con el mismo identificador: «{conexion.id}».")
        ids_conexion.add(conexion.id)

    nombres_salida: dict[str, str] = {}
    for nodo in nodos:
        if nodo.tipo == "accion":
            if not nodo.accion or not existe_accion(nodo.accion):
                raise ValueError(
                    f"El nodo «{nodo.nombre}» tiene una acción que no existe "
                    f"en el menú: «{nodo.accion}»."
                )
            if nodo.fuente_id is not None:
                raise ValueError(
                    f"El nodo de acción «{nodo.nombre}» no puede ser también una fuente."
                )
        elif nodo.tipo == "fuente":
            if not nodo.fuente_id:
                raise ValueError(f"El nodo fuente «{nodo.nombre}» no tiene fuente asignada.")
            if nodo.accion is not None:
                raise ValueError(f"El nodo fuente «{nodo.nombre}» no puede tener acción.")
        else:  # salida
            if nodo.accion is not None or nodo.fuente_id is not None:
                raise ValueError(f"El nodo salida «{nodo.nombre}» no puede tener acción ni fuente.")
            if not nodo.nombre.strip():
                raise ValueError("Pon un nombre a la salida.")
            clave = nodo.nombre.strip().casefold()
            if clave in nombres_salida:
                raise ValueError(
                    f"Ya hay una salida llamada «{nodo.nombre}». Pon un nombre "
                    "distinto a cada salida."
                )
            nombres_salida[clave] = nodo.id

    puertos_ocupados: set[tuple[str, int]] = set()
    entradas_por_nodo: dict[str, int] = {}
    for conexion in conexiones:
        if conexion.origen_id not in por_id:
            raise ValueError("Una conexión sale de un nodo que ya no existe.")
        if conexion.destino_id not in por_id:
            raise ValueError("Una conexión llega a un nodo que ya no existe.")
        if conexion.origen_id == conexion.destino_id:
            destino = por_id[conexion.destino_id]
            raise ValueError(f"El nodo «{destino.nombre}» no se puede conectar consigo mismo.")
        puerto = (conexion.destino_id, conexion.puerto)
        if puerto in puertos_ocupados:
            destino = por_id[conexion.destino_id]
            raise ValueError(
                f"El nodo «{destino.nombre}» ya tiene una conexión en esa "
                "entrada. Quita la anterior antes de conectar otra."
            )
        puertos_ocupados.add(puerto)
        entradas_por_nodo[conexion.destino_id] = entradas_por_nodo.get(conexion.destino_id, 0) + 1

    for nodo in nodos:
        admitidas = _entradas_admitidas(nodo)
        recibidas = entradas_por_nodo.get(nodo.id, 0)
        if nodo.tipo == "salida" and recibidas > 1:
            raise ValueError(f"La salida «{nodo.nombre}» solo puede recibir una tabla.")
        if recibidas > admitidas:
            raise ValueError(
                f"El nodo «{nodo.nombre}» admite {admitidas} entrada(s) y "
                f"tiene {recibidas} conexiones de entrada."
            )
        for conexion in conexiones:
            if conexion.destino_id == nodo.id and conexion.puerto >= max(admitidas, 1):
                if admitidas == 0:
                    raise ValueError(f"El nodo fuente «{nodo.nombre}» no recibe entradas.")
                raise ValueError(
                    f"El nodo «{nodo.nombre}» no tiene esa entrada: solo admite {admitidas}."
                )

    _comprobar_sin_ciclos(nodos, conexiones, por_id)


def _comprobar_sin_ciclos(
    nodos: list[Nodo], conexiones: list[Conexion], por_id: dict[str, Nodo]
) -> None:
    """Orden topológico de Kahn; si sobran nodos, hay un ciclo."""
    grado = {nodo.id: 0 for nodo in nodos}
    salientes: dict[str, list[str]] = {nodo.id: [] for nodo in nodos}
    for conexion in conexiones:
        grado[conexion.destino_id] += 1
        salientes[conexion.origen_id].append(conexion.destino_id)
    cola = [nodo.id for nodo in nodos if grado[nodo.id] == 0]
    visitados = 0
    while cola:
        actual = cola.pop(0)
        visitados += 1
        for destino in salientes[actual]:
            grado[destino] -= 1
            if grado[destino] == 0:
                cola.append(destino)
    if visitados < len(nodos):
        en_ciclo = [por_id[nodo_id].nombre for nodo_id, g in grado.items() if g > 0]
        lista = ", ".join(f"«{nombre}»" for nombre in en_ciclo)
        raise ValueError(
            f"Hay un ciclo en el flujo ({lista}): los datos no pueden volver "
            "a un nodo anterior. Quita una de esas conexiones."
        )


def _orden_topologico(nodos: list[Nodo], conexiones: list[Conexion]) -> list[Nodo]:
    """Nodos en orden de ejecución, respetando el orden de llegada."""
    por_id = {nodo.id: nodo for nodo in nodos}
    grado = {nodo.id: 0 for nodo in nodos}
    salientes: dict[str, list[str]] = {nodo.id: [] for nodo in nodos}
    for conexion in conexiones:
        grado[conexion.destino_id] += 1
        salientes[conexion.origen_id].append(conexion.destino_id)
    cola = [nodo.id for nodo in nodos if grado[nodo.id] == 0]
    orden: list[Nodo] = []
    while cola:
        actual = cola.pop(0)
        orden.append(por_id[actual])
        for destino in salientes[actual]:
            grado[destino] -= 1
            if grado[destino] == 0:
                cola.append(destino)
    return orden


def ancestros(nodo_id: str, conexiones: list[Conexion]) -> set[str]:
    """Nodo pedido y todos los que lo alimentan, directa o indirectamente.

    Es el alcance de una ejecución parcial «hasta» ese nodo.

    Args:
        nodo_id: nodo objetivo.
        conexiones: conexiones del lienzo.

    Returns:
        Ids del nodo y de sus ancestros.
    """
    necesarios = {nodo_id}
    pendientes = [nodo_id]
    while pendientes:
        actual = pendientes.pop()
        for conexion in conexiones:
            if conexion.destino_id == actual and conexion.origen_id not in necesarios:
                necesarios.add(conexion.origen_id)
                pendientes.append(conexion.origen_id)
    return necesarios


def descendientes(nodo_id: str, conexiones: list[Conexion]) -> set[str]:
    """Nodo pedido y todos los que se alimentan de él, directa o no.

    Es el alcance de una ejecución parcial «desde» ese nodo.

    Args:
        nodo_id: nodo objetivo.
        conexiones: conexiones del lienzo.

    Returns:
        Ids del nodo y de sus descendientes.
    """
    necesarios = {nodo_id}
    pendientes = [nodo_id]
    while pendientes:
        actual = pendientes.pop()
        for conexion in conexiones:
            if conexion.origen_id == actual and conexion.destino_id not in necesarios:
                necesarios.add(conexion.destino_id)
                pendientes.append(conexion.destino_id)
    return necesarios


def _tabla_de_salida(resultado: ResultadoNodo, salida: str) -> Tabla:
    """Tabla que sale de un nodo por su salida correcta o de error."""
    if salida == "correcta":
        return resultado.tabla
    return Tabla(
        resultado.tabla.columnas,
        [error.fila for error in resultado.filas_error],
    )


def ejecutar_flujo(
    nodos: list[Nodo],
    conexiones: list[Conexion],
    tablas_fuente: dict[str, Tabla],
    hasta_nodo_id: str | None = None,
    *,
    solo_nodos: set[str] | None = None,
    reutilizables: dict[str, ResultadoNodo] | None = None,
    al_empezar_paso: Callable[[Nodo, int, int], None] | None = None,
    al_terminar_paso: Callable[[Nodo, ResultadoNodo, int, int], None] | None = None,
    debe_detener: Callable[[], bool] | None = None,
) -> dict[str, ResultadoNodo]:
    """Ejecuta el flujo en orden topológico, con memo por nodo.

    Args:
        nodos: nodos del lienzo.
        conexiones: conexiones entre nodos.
        tablas_fuente: tabla en bruto de cada fuente, por id de fuente.
        hasta_nodo_id: si se da, solo se ejecuta ese nodo y los que lo
            alimentan (para la muestra de preparación).
        solo_nodos: alcance cerrado de una ejecución parcial (p. ej. el
            nodo objetivo y sus descendientes, para ejecutar «desde»
            él). Solo se ejecutan esos nodos y el progreso total es el
            tamaño del alcance. Las entradas que llegan desde fuera del
            alcance se toman de ``reutilizables``; si alguna no está
            ahí, el paso que la necesita queda ``omitido`` con el
            motivo, nunca con datos inventados. No se puede combinar
            con ``hasta_nodo_id``.
        reutilizables: resultados vigentes ya guardados por id de nodo;
            se usan tal cual sin recalcular el paso. También alimentan
            las entradas externas al alcance de ``solo_nodos``.
        al_empezar_paso: aviso de progreso (nodo, paso, total) antes de
            cada paso.
        al_terminar_paso: aviso de progreso (nodo, resultado, paso,
            total) tras cada paso.
        debe_detener: si devuelve ``True`` entre pasos, la ejecución se
            detiene y los pasos que faltan quedan ``omitido`` con el
            motivo «Ejecución detenida», nunca como resultado bueno.

    Returns:
        Resultado por id de nodo del alcance ejecutado, con estado por
        paso. Un nodo sin entrada conectada queda ``sin_conectar``; un
        nodo que falla queda ``error`` con el motivo en llano y sus
        dependientes ``omitido``; las demás ramas siguen. La entrada de
        un nodo es la salida correcta o de error de su predecesor según
        la conexión. El nodo salida pasa su entrada tal cual.

    Raises:
        ValueError: si el flujo no es válido (ver ``validar_flujo``), si
            el nodo pedido no existe o si se piden dos alcances a la vez.
    """
    validar_flujo(nodos, conexiones)
    por_id = {nodo.id: nodo for nodo in nodos}
    if hasta_nodo_id is not None and solo_nodos is not None:
        raise ValueError(
            "Elige un solo alcance: ejecutar hasta un paso o un conjunto "
            "de pasos, no los dos a la vez."
        )
    if hasta_nodo_id is not None:
        if hasta_nodo_id not in por_id:
            raise ValueError("Ese nodo ya no existe en el lienzo.")
        necesarios = ancestros(hasta_nodo_id, conexiones)
    elif solo_nodos is not None:
        if not solo_nodos <= set(por_id):
            raise ValueError("Ese nodo ya no existe en el lienzo.")
        necesarios = set(solo_nodos)
    else:
        necesarios = set(por_id)
    entradas_de: dict[str, dict[int, Conexion]] = {}
    for conexion in conexiones:
        entradas_de.setdefault(conexion.destino_id, {})[conexion.puerto] = conexion
    reutilizables = reutilizables or {}
    orden = [nodo for nodo in _orden_topologico(nodos, conexiones) if nodo.id in necesarios]
    total = len(orden)
    # Las entradas desde fuera del alcance (ejecución «desde») se toman
    # del resultado guardado vigente que trae reutilizables; esos nodos
    # no se ejecutan ni salen en el resultado devuelto.
    resultados: dict[str, ResultadoNodo] = {
        nodo_id: resultado
        for nodo_id, resultado in reutilizables.items()
        if nodo_id not in necesarios and nodo_id in por_id
    }
    detenido = False
    for indice, nodo in enumerate(orden, start=1):
        if al_empezar_paso is not None:
            al_empezar_paso(nodo, indice, total)
        inicio = time.perf_counter()
        if not detenido and debe_detener is not None and debe_detener():
            detenido = True
        if detenido:
            resultado = ResultadoNodo(
                Tabla(),
                (),
                ("Ejecución detenida antes de este paso.",),
                0,
                nodo.id,
                estado="omitido",
                motivo="Ejecución detenida antes de este paso.",
            )
            resultados[nodo.id] = resultado
            if al_terminar_paso is not None:
                al_terminar_paso(nodo, resultado, indice, total)
            continue
        if nodo.id in reutilizables:
            guardado = reutilizables[nodo.id]
            resultado = ResultadoNodo(
                guardado.tabla,
                guardado.filas_error,
                guardado.avisos,
                guardado.descartadas,
                nodo.id,
                guardado.errores_previos,
                estado="completado",
                filas_entrada=guardado.filas_entrada,
                duracion_ms=0,
                reutilizado=True,
                filas_salida_guardadas=guardado._filas_salida_guardadas,
                filas_error_guardadas=guardado._filas_error_guardadas,
            )
            resultados[nodo.id] = resultado
            if al_terminar_paso is not None:
                al_terminar_paso(nodo, resultado, indice, total)
            continue
        if nodo.tipo == "fuente":
            tabla = tablas_fuente.get(nodo.fuente_id or "")
            if tabla is None:
                resultado = ResultadoNodo(
                    Tabla(),
                    (),
                    ("Esta fuente todavía no tiene datos cargados.",),
                    0,
                    nodo.id,
                    estado="error",
                    motivo="Esta fuente todavía no tiene datos cargados.",
                )
            else:
                # La fuente también particiona: buenas a correcta, malas a error.
                resultado = ResultadoNodo.desde_resultado(
                    particionar(tabla),
                    nodo.id,
                    filas_entrada=len(tabla.filas),
                    duracion_ms=int((time.perf_counter() - inicio) * 1000),
                )
            resultados[nodo.id] = resultado
            if al_terminar_paso is not None:
                al_terminar_paso(nodo, resultado, indice, total)
            continue

        minimas = _entradas_minimas(nodo)
        conexiones_entrada = entradas_de.get(nodo.id, {})
        puertos = sorted(conexiones_entrada)
        if len(puertos) < minimas or any(
            puerto not in conexiones_entrada for puerto in range(minimas)
        ):
            if minimas == 2 and conexiones_entrada:
                aviso = (
                    "Conecta este nodo: le falta una de las dos tablas de "
                    "entrada para poder trabajar."
                )
            else:
                aviso = "Conecta este nodo a una tabla para ver el resultado."
            resultado = ResultadoNodo(
                Tabla(), (), (aviso,), 0, nodo.id, estado="sin_conectar", motivo=aviso
            )
            resultados[nodo.id] = resultado
            if al_terminar_paso is not None:
                al_terminar_paso(nodo, resultado, indice, total)
            continue

        # Una rama que falló no alimenta a sus dependientes: quedan
        # omitidos con el motivo, y las demás ramas siguen su camino.
        # Una entrada desde fuera del alcance sin resultado guardado
        # vigente tampoco alimenta: omitido, nunca datos inventados.
        sin_resultado = [
            por_id[conexiones_entrada[puerto].origen_id]
            for puerto in puertos
            if conexiones_entrada[puerto].origen_id not in resultados
        ]
        fallidos = [
            por_id[conexiones_entrada[puerto].origen_id]
            for puerto in puertos
            if conexiones_entrada[puerto].origen_id in resultados
            and resultados[conexiones_entrada[puerto].origen_id].estado != "completado"
        ]
        if sin_resultado or fallidos:
            if sin_resultado:
                nombres = ", ".join(f"«{previo.nombre}»" for previo in sin_resultado)
                motivo = (
                    f"No se ejecutó porque {nombres} no está en este alcance "
                    "y no hay un resultado guardado al día que reutilizar."
                )
            else:
                nombres = ", ".join(f"«{fallido.nombre}»" for fallido in fallidos)
                motivo = f"No se ejecutó porque {nombres} no se completó."
            resultado = ResultadoNodo(
                Tabla(), (), (motivo,), 0, nodo.id, estado="omitido", motivo=motivo
            )
            resultados[nodo.id] = resultado
            if al_terminar_paso is not None:
                al_terminar_paso(nodo, resultado, indice, total)
            continue

        entradas: list[Tabla] = []
        for puerto in puertos:
            conexion = conexiones_entrada[puerto]
            entradas.append(_tabla_de_salida(resultados[conexion.origen_id], conexion.salida))
        filas_entrada = sum(len(entrada.filas) for entrada in entradas)

        if nodo.tipo == "salida":
            conexion = conexiones_entrada[0]
            previo = resultados[conexion.origen_id]
            if conexion.salida == "correcta":
                # Pasa tal cual: tabla buena y filas de error del predecesor.
                resultado = ResultadoNodo(
                    previo.tabla,
                    previo.filas_error,
                    previo.avisos,
                    previo.descartadas,
                    nodo.id,
                    previo.errores_previos,
                    filas_entrada=filas_entrada,
                    duracion_ms=int((time.perf_counter() - inicio) * 1000),
                )
            else:
                resultado = ResultadoNodo(
                    entradas[0],
                    (),
                    previo.avisos,
                    0,
                    nodo.id,
                    previo.errores_previos,
                    filas_entrada=filas_entrada,
                    duracion_ms=int((time.perf_counter() - inicio) * 1000),
                )
            resultados[nodo.id] = resultado
            if al_terminar_paso is not None:
                al_terminar_paso(nodo, resultado, indice, total)
            continue

        # Las filas apartadas en error en nodos anteriores no llegan aquí:
        # se cuentan para avisar en el panel, no se pierden en silencio.
        # Excepción: «Cambiar el tipo» sobre la rama buena recibe también
        # las apartadas del paso anterior y rescata las que con el tipo
        # nuevo ya encajan (seguir el consejo de la app no pierde filas);
        # las que no, quedan en su propia salida de error, así que ya no
        # cuentan como previas.
        conexion_unica = conexiones_entrada.get(0)
        rescata = (
            nodo.accion == "cambiar_tipo"
            and conexion_unica is not None
            and conexion_unica.salida == "correcta"
        )
        # Apilar lleva las apartadas de cada entrada a su propia salida
        # de error: limpiar una sola vez sobre la junta las rescata.
        apila = nodo.accion == "apilar"
        errores_previos = 0
        for puerto in puertos:
            conexion = conexiones_entrada[puerto]
            previo = resultados[conexion.origen_id]
            errores_previos += previo.errores_previos
            if conexion.salida == "correcta" and not rescata and not apila:
                errores_previos += len(previo.filas_error)
        if rescata and conexion_unica is not None:
            filas_entrada += len(resultados[conexion_unica.origen_id].filas_error)
        if apila:
            filas_entrada += sum(
                len(resultados[conexiones_entrada[puerto].origen_id].filas_error)
                for puerto in puertos
                if conexiones_entrada[puerto].salida == "correcta"
            )
        try:
            if rescata and conexion_unica is not None:
                resultado_accion = cambiar_tipo_con_rescate(
                    nodo.parametros,
                    entradas[0],
                    resultados[conexion_unica.origen_id].filas_error,
                )
            elif apila:
                resultado_accion = apilar_con_apartadas(
                    nodo.parametros,
                    entradas,
                    [
                        resultados[conexiones_entrada[puerto].origen_id].filas_error
                        if conexiones_entrada[puerto].salida == "correcta"
                        else ()
                        for puerto in puertos
                    ],
                )
            else:
                resultado_accion = ejecutar_accion(nodo.accion or "", nodo.parametros, entradas)
        except ValueError as error:
            # Un nodo sin configurar o con parámetros que no encajan queda
            # en error con el motivo en llano; no contamina las demás
            # ramas ni se presenta como resultado vacío bueno.
            motivo = f"El nodo «{nodo.nombre}» todavía no puede trabajar: {error}"
            resultado = ResultadoNodo(
                Tabla(),
                (),
                (motivo,),
                0,
                nodo.id,
                errores_previos,
                estado="error",
                motivo=motivo,
                filas_entrada=filas_entrada,
                duracion_ms=int((time.perf_counter() - inicio) * 1000),
            )
            resultados[nodo.id] = resultado
            if al_terminar_paso is not None:
                al_terminar_paso(nodo, resultado, indice, total)
            continue
        except Exception:
            motivo = (
                f"El nodo «{nodo.nombre}» no ha podido trabajar con estos "
                "datos: algún valor es demasiado grande o no encaja. "
                "Revisa su configuración y las filas de entrada."
            )
            resultado = ResultadoNodo(
                Tabla(),
                (),
                (motivo,),
                0,
                nodo.id,
                errores_previos,
                estado="error",
                motivo=motivo,
                filas_entrada=filas_entrada,
                duracion_ms=int((time.perf_counter() - inicio) * 1000),
            )
            resultados[nodo.id] = resultado
            if al_terminar_paso is not None:
                al_terminar_paso(nodo, resultado, indice, total)
            continue
        resultado = ResultadoNodo.desde_resultado(
            resultado_accion,
            nodo.id,
            errores_previos,
            filas_entrada=filas_entrada,
            duracion_ms=int((time.perf_counter() - inicio) * 1000),
        )
        resultados[nodo.id] = resultado
        if al_terminar_paso is not None:
            al_terminar_paso(nodo, resultado, indice, total)
    # Solo el alcance ejecutado: lo reutilizado de fuera no se presenta
    # como ejecutado en esta pasada.
    return {nodo_id: resultados[nodo_id] for nodo_id in necesarios if nodo_id in resultados}
