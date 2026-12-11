"""Validación y ejecución del flujo del lienzo (nodos y conexiones)."""

from .dominio import Conexion, Nodo
from .nodos import (
    FilaError,
    ResultadoAccion,
    accion_por_id,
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
        """
        super().__init__(tabla, filas_error, avisos, descartadas)
        self._nodo_id = nodo_id
        self._errores_previos = errores_previos

    @property
    def errores_previos(self) -> int:
        """Filas apartadas en error antes de llegar a este nodo."""
        return self._errores_previos

    @property
    def nodo_id(self) -> str | None:
        """Nodo que produjo el resultado."""
        return self._nodo_id

    @property
    def columnas(self) -> tuple[Columna, ...]:
        """Columnas de la tabla resultante."""
        return self._tabla.columnas

    @classmethod
    def desde_resultado(
        cls, resultado: ResultadoAccion, nodo_id: str, errores_previos: int = 0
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
        )


def _entradas_admitidas(nodo: Nodo) -> int:
    """Cuántas entradas admite un nodo según su tipo y acción."""
    if nodo.tipo == "fuente":
        return 0
    if nodo.tipo == "salida":
        return 1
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


def _ancestros(hasta_nodo_id: str, conexiones: list[Conexion]) -> set[str]:
    """Nodo pedido y todos los que lo alimentan."""
    necesarios = {hasta_nodo_id}
    pendientes = [hasta_nodo_id]
    while pendientes:
        actual = pendientes.pop()
        for conexion in conexiones:
            if conexion.destino_id == actual and conexion.origen_id not in necesarios:
                necesarios.add(conexion.origen_id)
                pendientes.append(conexion.origen_id)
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
) -> dict[str, ResultadoNodo]:
    """Ejecuta el flujo en orden topológico, con memo por nodo.

    Args:
        nodos: nodos del lienzo.
        conexiones: conexiones entre nodos.
        tablas_fuente: tabla en bruto de cada fuente, por id de fuente.
        hasta_nodo_id: si se da, solo se ejecuta ese nodo y los que lo
            alimentan (para la vista previa).

    Returns:
        Resultado por id de nodo. Un nodo sin entrada conectada (y que no es
        fuente) produce una tabla vacía con el aviso «Conecta este nodo…»,
        sin excepción. La entrada de un nodo es la salida correcta o de
        error de su predecesor según la conexión. El nodo salida pasa su
        entrada tal cual.

    Raises:
        ValueError: si el flujo no es válido (ver ``validar_flujo``), si el
            nodo pedido no existe o si los parámetros de una acción no
            encajan con su entrada.
    """
    validar_flujo(nodos, conexiones)
    por_id = {nodo.id: nodo for nodo in nodos}
    if hasta_nodo_id is not None:
        if hasta_nodo_id not in por_id:
            raise ValueError("Ese nodo ya no existe en el lienzo.")
        necesarios = _ancestros(hasta_nodo_id, conexiones)
    else:
        necesarios = set(por_id)
    entradas_de: dict[str, dict[int, Conexion]] = {}
    for conexion in conexiones:
        entradas_de.setdefault(conexion.destino_id, {})[conexion.puerto] = conexion

    resultados: dict[str, ResultadoNodo] = {}
    for nodo in _orden_topologico(nodos, conexiones):
        if nodo.id not in necesarios:
            continue
        if nodo.tipo == "fuente":
            tabla = tablas_fuente.get(nodo.fuente_id or "")
            if tabla is None:
                resultados[nodo.id] = ResultadoNodo(
                    Tabla(),
                    (),
                    ("Esta fuente todavía no tiene datos cargados.",),
                    0,
                    nodo.id,
                )
            else:
                # La fuente también particiona: buenas a correcta, malas a error.
                resultados[nodo.id] = ResultadoNodo.desde_resultado(particionar(tabla), nodo.id)
            continue

        admitidas = _entradas_admitidas(nodo)
        conexiones_entrada = entradas_de.get(nodo.id, {})
        if any(puerto not in conexiones_entrada for puerto in range(admitidas)):
            if admitidas == 2 and conexiones_entrada:
                aviso = (
                    "Conecta este nodo: le falta una de las dos tablas de "
                    "entrada para poder trabajar."
                )
            else:
                aviso = "Conecta este nodo a una tabla para ver el resultado."
            resultados[nodo.id] = ResultadoNodo(Tabla(), (), (aviso,), 0, nodo.id)
            continue

        entradas: list[Tabla] = []
        for puerto in range(admitidas):
            conexion = conexiones_entrada[puerto]
            entradas.append(_tabla_de_salida(resultados[conexion.origen_id], conexion.salida))

        if nodo.tipo == "salida":
            conexion = conexiones_entrada[0]
            previo = resultados[conexion.origen_id]
            if conexion.salida == "correcta":
                # Pasa tal cual: tabla buena y filas de error del predecesor.
                resultados[nodo.id] = ResultadoNodo(
                    previo.tabla,
                    previo.filas_error,
                    previo.avisos,
                    previo.descartadas,
                    nodo.id,
                    previo.errores_previos,
                )
            else:
                resultados[nodo.id] = ResultadoNodo(
                    entradas[0], (), previo.avisos, 0, nodo.id, previo.errores_previos
                )
            continue

        # Las filas apartadas en error en nodos anteriores no llegan aquí:
        # se cuentan para avisar en la vista previa, no se pierden en silencio.
        errores_previos = 0
        for puerto in range(admitidas):
            conexion = conexiones_entrada[puerto]
            previo = resultados[conexion.origen_id]
            errores_previos += previo.errores_previos
            if conexion.salida == "correcta":
                errores_previos += len(previo.filas_error)
        try:
            resultado = ejecutar_accion(nodo.accion or "", nodo.parametros, entradas)
        except ValueError as error:
            # Un nodo sin configurar o con parámetros que no encajan no
            # contamina el resto del lienzo: su resultado es una tabla
            # vacía con el motivo en lenguaje llano y las demás ramas
            # (salidas e informes incluidos) siguen calculando.
            resultados[nodo.id] = ResultadoNodo(
                Tabla(),
                (),
                (f"El nodo «{nodo.nombre}» todavía no puede trabajar: {error}",),
                0,
                nodo.id,
                errores_previos,
            )
            continue
        resultados[nodo.id] = ResultadoNodo.desde_resultado(resultado, nodo.id, errores_previos)
    return resultados
