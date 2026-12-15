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
    clave_grupo_repetir,
    ejecutar_accion,
    existe_accion,
    particionar,
    tabla_errores_con_motivo,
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
    if nodo.tipo == "repetir":
        return 1
    if nodo.tipo in ("fuente", "salida"):
        return _entradas_admitidas(nodo)
    return int(accion_por_id(nodo.accion or "")["num_entradas"])


def _es_puerto_caja(conexion: Conexion) -> bool:
    """Conexión de puerto declarado de una caja (entrada_N/salida_caja)."""
    return conexion.salida.startswith("entrada_") or conexion.salida == "salida_caja"


def validar_flujo(nodos: list[Nodo], conexiones: list[Conexion]) -> None:
    """Comprueba que el flujo del lienzo es coherente, nivel a nivel.

    El lienzo principal y el interior de cada caja «Repetir por cada…»
    se validan por separado: ninguna conexión cruza la pared de una
    caja salvo sus puertos declarados (``entrada_N`` hacia un paso de
    dentro y una única ``salida_caja`` desde un paso de dentro). En
    esta versión no se puede repetir dentro de otra repetición.

    Args:
        nodos: nodos del lienzo (principales y de dentro de cajas).
        conexiones: conexiones entre nodos.

    Raises:
        ValueError: en lenguaje llano si hay ids repetidos, una acción
            desconocida, una conexión a un nodo que no existe, una
            autoconexión, un ciclo, más entradas de las que admite la
            acción, dos conexiones al mismo puerto, una salida con más
            de una entrada o con el nombre vacío o repetido entre
            salidas, un nodo fuente sin fuente, una caja dentro de otra
            o una conexión que cruza la pared de una caja.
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
        if nodo.padre_id is not None:
            padre = por_id.get(nodo.padre_id)
            if padre is None or padre.tipo != "repetir":
                raise ValueError(
                    f"El paso «{nodo.nombre}» dice estar dentro de una caja "
                    "que ya no existe. Sácalo de la caja o vuelve a crearla."
                )
            if nodo.tipo == "repetir":
                raise ValueError(
                    "De momento no se puede repetir dentro de otra "
                    "repetición: saca la caja interior al lienzo principal."
                )
            if nodo.tipo != "accion":
                raise ValueError(
                    f"Dentro de «{padre.nombre}» solo puede haber pasos: "
                    f"«{nodo.nombre}» es una fuente o una salida y va fuera, "
                    "en el lienzo principal."
                )
        if nodo.tipo in ("accion", "repetir"):
            if not nodo.accion or not existe_accion(nodo.accion):
                raise ValueError(
                    f"El nodo «{nodo.nombre}» tiene una acción que no existe "
                    f"en el menú: «{nodo.accion}»."
                )
            if nodo.tipo == "repetir" and nodo.accion != "repetir_por_cada":
                raise ValueError(f"La caja «{nodo.nombre}» no es una repetición válida.")
            if nodo.tipo == "accion" and nodo.accion == "repetir_por_cada":
                raise ValueError(f"«{nodo.nombre}» es una caja de repetición, no un paso suelto.")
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

    puertos_ocupados: set[tuple[str, int, bool]] = set()
    entradas_por_nodo: dict[str, int] = {}
    salidas_caja: dict[str, int] = {}
    for conexion in conexiones:
        if conexion.origen_id not in por_id:
            raise ValueError("Una conexión sale de un nodo que ya no existe.")
        if conexion.destino_id not in por_id:
            raise ValueError("Una conexión llega a un nodo que ya no existe.")
        if conexion.origen_id == conexion.destino_id:
            destino = por_id[conexion.destino_id]
            raise ValueError(f"El nodo «{destino.nombre}» no se puede conectar consigo mismo.")
        origen = por_id[conexion.origen_id]
        destino = por_id[conexion.destino_id]
        if conexion.salida.startswith("entrada_"):
            if origen.tipo != "repetir" or destino.padre_id != origen.id:
                raise ValueError(
                    "Esa conexión de entrada de caja no llega a un paso "
                    f"de dentro de «{origen.nombre}»."
                )
        elif conexion.salida == "salida_caja":
            if destino.tipo != "repetir" or origen.padre_id != destino.id:
                raise ValueError(
                    "La salida de una caja tiene que salir de un paso de "
                    f"dentro de «{destino.nombre}»."
                )
            if conexion.puerto != 0:
                raise ValueError("La salida de la caja usa siempre su puerto único.")
            salidas_caja[destino.id] = salidas_caja.get(destino.id, 0) + 1
            if salidas_caja[destino.id] > 1:
                raise ValueError(
                    f"«{destino.nombre}» ya tiene un paso de dentro como "
                    "salida de la caja: elige uno solo."
                )
            continue
        elif origen.padre_id != destino.padre_id:
            raise ValueError(
                f"La conexión de «{origen.nombre}» a «{destino.nombre}» "
                "cruza la pared de una caja: dentro y fuera solo se "
                "comunican por las entradas y la salida declaradas de la caja."
            )
        puerto = (conexion.destino_id, conexion.puerto, False)
        if puerto in puertos_ocupados:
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
            if (
                conexion.destino_id == nodo.id
                and conexion.salida != "salida_caja"
                and conexion.puerto >= max(admitidas, 1)
            ):
                if admitidas == 0:
                    raise ValueError(f"El nodo fuente «{nodo.nombre}» no recibe entradas.")
                raise ValueError(
                    f"El nodo «{nodo.nombre}» no tiene esa entrada: solo admite {admitidas}."
                )

    # Ciclos por nivel: los puertos de caja no son aristas del grafo.
    _comprobar_sin_ciclos(nodos, [c for c in conexiones if not _es_puerto_caja(c)], por_id)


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
            if _es_puerto_caja(conexion):
                continue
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
            if _es_puerto_caja(conexion):
                continue
            if conexion.origen_id == actual and conexion.destino_id not in necesarios:
                necesarios.add(conexion.destino_id)
                pendientes.append(conexion.destino_id)
    return necesarios


def _tabla_de_salida(resultado: ResultadoNodo, salida: str, *, con_motivo: bool = False) -> Tabla:
    """Tabla que sale de un nodo por su salida correcta o de error.

    Con ``con_motivo`` (la conexión de error llega a «Ver filas con
    errores», elección explícita en el lienzo) las filas apartadas
    llevan su motivo en una columna final visible y exportable; sin
    él, la salida de error sigue siendo la tabla tal cual, como
    siempre.
    """
    if salida == "correcta":
        return resultado.tabla
    if con_motivo:
        return tabla_errores_con_motivo(resultado.tabla.columnas, resultado.filas_error)
    return Tabla(
        resultado.tabla.columnas,
        [error.fila for error in resultado.filas_error],
    )


def _clonar_nodo(nodo: Nodo, padre_id: str | None) -> Nodo:
    """Copia de un nodo para ejecutar el interior de una caja."""
    return Nodo(
        nodo.id,
        nodo.proyecto_id,
        nodo.tipo,
        nodo.accion,
        nodo.fuente_id,
        nodo.nombre,
        dict(nodo.parametros),
        nodo.x,
        nodo.y,
        padre_id=padre_id,
    )


def _ejecutar_caja(
    caja: Nodo,
    entradas: list[Tabla],
    puertos_entrada: list[int],
    nodos: list[Nodo],
    conexiones: list[Conexion],
    *,
    errores_previos: int,
    debe_detener: Callable[[], bool] | None,
) -> ResultadoNodo:
    """Ejecuta los pasos de dentro una vez por cada valor y junta.

    Args:
        caja: nodo ``repetir`` con ``columna`` y declaración de entradas
            en sus parámetros.
        entradas: tablas que llegan a la caja, en orden de puerto.
        puertos_entrada: puerto externo de cada tabla de ``entradas``.
        nodos: todos los nodos del flujo (para localizar los de dentro).
        conexiones: todas las conexiones (puertos e internas).
        errores_previos: apartadas anteriores a la caja.
        debe_detener: se consulta entre valores, nunca a mitad de uno.

    Returns:
        Tabla juntada en orden estable (valores por primera aparición,
        filas en su orden dentro de cada valor), apartadas de dentro
        con su procedencia (valor y paso) y estado ``completado``,
        ``parcial`` si algún valor no pudo completarse y los demás sí,
        o ``error`` si no se completó ninguno o la caja no está
        configurada. Nunca un parcial disfrazado de bueno.
    """
    parametros = caja.parametros
    columna = str(parametros.get("columna") or "").strip()
    filas_entrada = sum(len(entrada.filas) for entrada in entradas)
    # Descartadas de dentro acumuladas: también cuentan si la caja
    # luego falla (columnas que no juntan, ningún valor completa).
    descartadas_acumuladas = [0]

    def fallo(motivo: str) -> ResultadoNodo:
        return ResultadoNodo(
            Tabla(),
            (),
            (motivo,),
            descartadas_acumuladas[0],
            caja.id,
            errores_previos,
            estado="error",
            motivo=motivo,
            filas_entrada=filas_entrada,
        )

    if not columna:
        return fallo(
            f"«{caja.nombre}» todavía no puede trabajar: elige la columna "
            "por la que repetir (cliente, portal, obra…)."
        )
    hijos = [nodo for nodo in nodos if nodo.padre_id == caja.id]
    if not hijos:
        return fallo(
            f"«{caja.nombre}» todavía no puede trabajar: abre la caja y "
            "pon dentro los pasos que se repiten."
        )
    salida_desde = next(
        (
            conexion.origen_id
            for conexion in conexiones
            if conexion.destino_id == caja.id and conexion.salida == "salida_caja"
        ),
        None,
    )
    if salida_desde is None:
        return fallo(
            f"«{caja.nombre}» todavía no puede trabajar: elige de qué paso "
            "de dentro sale el resultado de la caja."
        )
    puertos_internos: dict[int, list[Conexion]] = {}
    for conexion in conexiones:
        if conexion.origen_id == caja.id and conexion.salida.startswith("entrada_"):
            puertos_internos.setdefault(int(conexion.salida.split("_")[1]), []).append(conexion)
    declaradas = parametros.get("entradas")
    if not isinstance(declaradas, list):
        declaradas = []

    def declaracion(puerto: int) -> dict:
        if puerto < len(declaradas) and isinstance(declaradas[puerto], dict):
            return declaradas[puerto]
        return {}

    # Reparto: una sola regla de clave, la de conciliar por grupo. Las
    # filas sin valor forman su grupo visible, nunca desaparecen.
    orden_valores: list[tuple[str, object]] = []
    etiquetas: dict[tuple[str, object], str] = {}
    crudos: dict[tuple[str, object], object] = {}
    repartos: dict[int, dict[tuple[str, object], list[dict]]] = {}
    hay_repartida = False
    for tabla, puerto in zip(entradas, puertos_entrada, strict=True):
        decl = declaracion(puerto)
        if decl.get("modo") == "compartida":
            continue
        hay_repartida = True
        columna_tabla = str(decl.get("columna") or columna)
        if columna_tabla not in {c.nombre for c in tabla.columnas}:
            return fallo(
                f"«{caja.nombre}» todavía no puede trabajar: la tabla que "
                f"entra por la entrada {puerto + 1} no tiene la columna "
                f"«{columna_tabla}» por la que repartir."
            )
        reparto: dict[tuple[str, object], list[dict]] = {}
        for fila in tabla.filas:
            clave = clave_grupo_repetir(fila.get(columna_tabla))
            if clave not in etiquetas:
                orden_valores.append(clave)
                crudo = fila.get(columna_tabla)
                crudos[clave] = crudo
                etiquetas[clave] = f"(sin {columna})" if clave[0] == "sin_valor" else str(crudo)
            reparto.setdefault(clave, []).append(fila)
        repartos[puerto] = reparto
    if not hay_repartida:
        return fallo(
            f"«{caja.nombre}» todavía no puede trabajar: al menos una "
            "tabla tiene que entrar repartida por la columna; si todas "
            "son compartidas no hay valores por los que repetir."
        )
    for puerto in puertos_entrada:
        if puerto not in puertos_internos:
            return fallo(
                f"«{caja.nombre}» todavía no puede trabajar: la tabla de "
                f"la entrada {puerto + 1} no llega a ningún paso de dentro. "
                "Abre la caja y di a qué paso llega."
            )
    for puerto in puertos_internos:
        if puerto not in puertos_entrada:
            return fallo(
                f"«{caja.nombre}» todavía no puede trabajar: dentro se "
                f"espera una tabla por la entrada {puerto + 1} y fuera no "
                "hay ninguna conectada a la caja por ahí."
            )

    internas = [
        conexion
        for conexion in conexiones
        if conexion.origen_id in {hijo.id for hijo in hijos}
        and conexion.destino_id in {hijo.id for hijo in hijos}
    ]
    # Apartadas terminales: las que otro paso de dentro no consume ya
    # (rescate de «Cambiar el tipo», apilar o rama de error), para no
    # contar dos veces ni contar las rescatadas.
    por_id_hijo = {hijo.id: hijo for hijo in hijos}
    consumen_error: set[str] = set()
    for conexion in internas:
        destino = por_id_hijo[conexion.destino_id]
        if conexion.salida == "error" or destino.accion in ("cambiar_tipo", "apilar"):
            consumen_error.add(conexion.origen_id)

    tipo_columna = next(
        (
            c.tipo
            for tabla, puerto in zip(entradas, puertos_entrada, strict=True)
            if declaracion(puerto).get("modo") != "compartida"
            for c in tabla.columnas
            if c.nombre == str(declaracion(puerto).get("columna") or columna)
        ),
        "texto",
    )

    valores = orden_valores or [("sin_valores", None)]
    juntadas: list[dict] = []
    columnas_junta: tuple[Columna, ...] | None = None
    apartadas: list[FilaError] = []
    apartadas_por_valor: dict[str, int] = {}
    avisos: list[str] = []
    fallidos: list[tuple[str, str]] = []
    completados = 0
    detenido = False
    for clave in valores:
        etiqueta = etiquetas.get(clave, "(sin valores)")
        if debe_detener is not None and debe_detener():
            detenido = True
            fallidos.append((etiqueta, "ejecución detenida"))
            continue
        nodos_dentro: list[Nodo] = [_clonar_nodo(hijo, None) for hijo in hijos]
        conexiones_dentro: list[Conexion] = list(internas)
        directas: dict[str, Tabla] = {}
        for tabla, puerto in zip(entradas, puertos_entrada, strict=True):
            decl = declaracion(puerto)
            if decl.get("modo") == "compartida":
                subtabla = tabla
            else:
                subtabla = Tabla(tabla.columnas, repartos.get(puerto, {}).get(clave, []))
            for conexion in puertos_internos.get(puerto, []):
                id_entrada = f"__entrada_{caja.id}_{puerto}_{conexion.destino_id}_{conexion.puerto}"
                nodos_dentro.append(
                    Nodo(
                        id_entrada,
                        caja.proyecto_id,
                        "fuente",
                        None,
                        id_entrada,
                        f"Entrada {puerto + 1} de la caja",
                        {},
                        0,
                        0,
                    )
                )
                conexiones_dentro.append(
                    Conexion(
                        f"__conexion_{id_entrada}",
                        caja.proyecto_id,
                        id_entrada,
                        conexion.destino_id,
                        "correcta",
                        conexion.puerto,
                    )
                )
                directas[id_entrada] = subtabla
        resultados = ejecutar_flujo(
            nodos_dentro,
            conexiones_dentro,
            {},
            _directas=directas,
        )
        # Descartadas de TODOS los pasos de dentro, no solo del que
        # da la salida: un «quitar duplicados» intermedio descarta
        # filas de verdad y la cuenta de la caja debe decirlo,
        # también si este valor luego no completa.
        for hijo in hijos:
            resultado_hijo = resultados.get(hijo.id)
            if resultado_hijo is not None:
                descartadas_acumuladas[0] += resultado_hijo.descartadas
        # Apartadas de dentro con procedencia, también si el valor falla.
        for hijo in hijos:
            resultado_hijo = resultados.get(hijo.id)
            if (
                resultado_hijo is None
                or hijo.id in consumen_error
                or not resultado_hijo.filas_error
            ):
                continue
            for error in resultado_hijo.filas_error:
                fila = dict(error.fila)
                if columna not in fila:
                    fila[columna] = crudos.get(clave)
                apartadas.append(
                    FilaError(
                        fila,
                        error.columnas_malas,
                        f"{etiqueta} · paso «{hijo.nombre}»: {error.motivo}",
                    )
                )
                apartadas_por_valor[etiqueta] = apartadas_por_valor.get(etiqueta, 0) + 1
        resultado_salida = resultados.get(salida_desde)
        if resultado_salida is None or resultado_salida.estado not in (
            "completado",
            "parcial",
        ):
            motivo = (
                resultado_salida.motivo
                if resultado_salida is not None and resultado_salida.motivo
                else "no se completó"
            )
            fallidos.append((etiqueta, motivo))
            continue
        tabla_valor = resultado_salida.tabla
        columnas_valor = list(tabla_valor.columnas)
        filas_valor = [dict(fila) for fila in tabla_valor.filas]
        if columna not in {c.nombre for c in columnas_valor}:
            # La rama quitó la columna de repetición: se repone, es la
            # identidad de cada fila juntada.
            columnas_valor.insert(0, Columna(columna, tipo_columna))
            for fila in filas_valor:
                fila[columna] = crudos.get(clave)
        elif crudos.get(clave) is not None:
            # La rama la dejó vacía en alguna fila (p. ej. solo-banco al
            # conciliar): la identidad del valor manda.
            for fila in filas_valor:
                if fila.get(columna) is None or fila.get(columna) == "":
                    fila[columna] = crudos.get(clave)
        if columnas_junta is None:
            columnas_junta = tuple(columnas_valor)
        elif [(c.nombre, c.tipo) for c in columnas_valor] != [
            (c.nombre, c.tipo) for c in columnas_junta
        ]:
            return fallo(
                f"«{caja.nombre}» no puede juntar los resultados: para "
                f"«{etiqueta}» salen las columnas "
                f"{', '.join(c.nombre for c in columnas_valor)} y para los "
                f"anteriores {', '.join(c.nombre for c in columnas_junta)}. "
                "Todos los valores tienen que producir las mismas columnas "
                "y tipos; no se junta a medias."
            )
        juntadas.extend(filas_valor)
        completados += 1

    total_valores = len(orden_valores)
    if len(orden_valores) > 500:
        avisos.append(
            f"«{columna}» tiene {len(orden_valores)} valores distintos: "
            "los pasos de dentro se han hecho una vez por cada uno. Si "
            "querías repetir por algo con menos valores (cliente, "
            "portal, obra), revisa la columna elegida."
        )
    if apartadas:
        detalle = ", ".join(
            f"{etiqueta} ({numero})" for etiqueta, numero in list(apartadas_por_valor.items())[:6]
        )
        if len(apartadas_por_valor) > 6:
            detalle += f" y {len(apartadas_por_valor) - 6} valores más"
        avisos.append(f"{len(apartadas)} fila(s) apartadas dentro de la caja: {detalle}.")
    if not orden_valores:
        avisos.append(
            f"Sin filas que repartir por «{columna}»: la caja sale vacía "
            "con las columnas que producirían sus pasos."
        )
    if completados == 0:
        motivos = "; ".join(f"«{etiqueta}»: {motivo}" for etiqueta, motivo in fallidos[:4])
        return fallo(
            f"«{caja.nombre}» no se ha completado para ningún valor de «{columna}». {motivos}"
        )
    if fallidos:
        detalle_fallos = "; ".join(f"«{etiqueta}»: {motivo}" for etiqueta, motivo in fallidos[:4])
        if len(fallidos) > 4:
            detalle_fallos += f"; y {len(fallidos) - 4} valores más"
        motivo_parcial = (
            f"Completado para {completados} de {total_valores} valores de "
            f"«{columna}»: la tabla juntada lleva solo los completados. "
            f"No se completó para {detalle_fallos}."
        )
        avisos.append(motivo_parcial)
        estado = "parcial"
    else:
        motivo_parcial = ""
        estado = "completado"
        if total_valores:
            avisos.append(
                f"Repetido por cada valor de «{columna}»: {total_valores} "
                f"valores, {len(juntadas)} filas juntadas."
            )
    if detenido:
        avisos.append("Ejecución detenida entre valores de la caja.")
    return ResultadoNodo(
        Tabla(columnas_junta or (), juntadas),
        tuple(apartadas),
        tuple(avisos),
        descartadas_acumuladas[0],
        caja.id,
        errores_previos,
        estado=estado,
        motivo=motivo_parcial,
        filas_entrada=filas_entrada,
    )


def _reconciliar_errores_previos(
    resultados: dict[str, ResultadoNodo],
    orden: list[Nodo],
    entradas_de: dict[str, dict[int, Conexion]],
    por_id: dict[str, Nodo],
) -> None:
    """Recuenta las apartadas previas por procedencia, sin duplicar.

    En un diamante (una fuente alimenta dos ramas que luego se unen)
    la fila apartada en la fuente llegaba a la unión por las dos
    ramas y se contaba dos veces: el aviso decía 2 filas que no
    pasaron cuando solo era 1. Cada apartada tiene identidad (nodo
    que la apartó y su posición) y las previas de un nodo son la
    unión de las de sus entradas, no la suma.
    """
    previos_de: dict[str, set[tuple[str, int]]] = {}
    propios_de: dict[str, set[tuple[str, int]]] = {}

    def cuenta_errores(resultado: ResultadoNodo) -> int:
        guardadas = resultado._filas_error_guardadas
        return guardadas if guardadas is not None else len(resultado.filas_error)

    def calcular(nodo_id: str, en_curso: frozenset[str] = frozenset()) -> None:
        if nodo_id in previos_de or nodo_id in en_curso:
            return
        nodo = por_id.get(nodo_id)
        resultado = resultados.get(nodo_id)
        if nodo is None or resultado is None:
            previos_de[nodo_id] = set()
            propios_de[nodo_id] = set()
            return
        conexiones_entrada = entradas_de.get(nodo_id, {})
        for conexion in conexiones_entrada.values():
            if conexion.origen_id in resultados:
                calcular(conexion.origen_id, en_curso | {nodo_id})
        propios = {(nodo_id, indice) for indice in range(cuenta_errores(resultado))}
        if nodo.tipo == "fuente" or resultado.estado in ("omitido", "sin_conectar"):
            previos_de[nodo_id] = set()
            propios_de[nodo_id] = propios
            resultado._errores_previos = 0
            return
        if nodo.tipo == "salida" and conexiones_entrada:
            conexion = conexiones_entrada[sorted(conexiones_entrada)[0]]
            previos_de[nodo_id] = set(previos_de.get(conexion.origen_id, set()))
            propios_de[nodo_id] = (
                set(propios_de.get(conexion.origen_id, set()))
                if conexion.salida == "correcta"
                else set()
            )
            resultado._errores_previos = len(previos_de[nodo_id])
            return
        conexion_unica = conexiones_entrada.get(0)
        rescata = (
            nodo.accion == "cambiar_tipo"
            and conexion_unica is not None
            and conexion_unica.salida == "correcta"
        )
        apila = nodo.accion == "apilar"
        previos: set[tuple[str, int]] = set()
        apartadas_entradas: set[tuple[str, int]] = set()
        for conexion in conexiones_entrada.values():
            previos |= previos_de.get(conexion.origen_id, set())
            if conexion.salida == "correcta":
                apartadas_entradas |= propios_de.get(conexion.origen_id, set())
                if not rescata and not apila:
                    previos |= propios_de.get(conexion.origen_id, set())
        if not conexiones_entrada and resultado.errores_previos:
            # Reutilizado sin sus entradas en esta pasada: no se sabe
            # de qué nodos venían; se conservan como propias de él.
            previos = {(nodo_id, -1 - indice) for indice in range(resultado.errores_previos)}
        previos_de[nodo_id] = previos
        if rescata and conexion_unica is not None:
            # Las que siguen apartadas tras el rescate son las mismas
            # filas: conservan su identidad para no contarlas dos
            # veces si otra rama también las trae como previas.
            heredadas = sorted(propios_de.get(conexion_unica.origen_id, set()))
            reutilizadas = set(heredadas[: cuenta_errores(resultado)])
            nuevas = {
                (nodo_id, indice) for indice in range(cuenta_errores(resultado) - len(reutilizadas))
            }
            propios_de[nodo_id] = reutilizadas | nuevas
        elif apila:
            nuevas_cuenta = max(0, cuenta_errores(resultado) - len(apartadas_entradas))
            propios_de[nodo_id] = apartadas_entradas | {
                (nodo_id, indice) for indice in range(nuevas_cuenta)
            }
        else:
            propios_de[nodo_id] = propios
        resultado._errores_previos = len(previos)

    for nodo in orden:
        calcular(nodo.id)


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
    _directas: dict[str, Tabla] | None = None,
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
    # La caja se ejecuta entera: pedir un paso de dentro equivale a
    # pedir su caja (ejecución parcial dentro de la caja, fuera de v1).
    if hasta_nodo_id is not None and hasta_nodo_id in por_id:
        hasta_nodo_id = por_id[hasta_nodo_id].padre_id or hasta_nodo_id
    if solo_nodos is not None:
        solo_nodos = {
            (por_id[nodo_id].padre_id or nodo_id) if nodo_id in por_id else nodo_id
            for nodo_id in solo_nodos
        }
    principales = [nodo for nodo in nodos if nodo.padre_id is None]
    ids_principales = {nodo.id for nodo in principales}
    conexiones_principales = [
        conexion
        for conexion in conexiones
        if conexion.origen_id in ids_principales
        and conexion.destino_id in ids_principales
        and not _es_puerto_caja(conexion)
    ]
    if hasta_nodo_id is not None and solo_nodos is not None:
        raise ValueError(
            "Elige un solo alcance: ejecutar hasta un paso o un conjunto "
            "de pasos, no los dos a la vez."
        )
    if hasta_nodo_id is not None:
        if hasta_nodo_id not in por_id:
            raise ValueError("Ese nodo ya no existe en el lienzo.")
        necesarios = ancestros(hasta_nodo_id, conexiones_principales)
    elif solo_nodos is not None:
        if not solo_nodos <= {nodo.id for nodo in principales}:
            raise ValueError("Ese nodo ya no existe en el lienzo.")
        necesarios = set(solo_nodos)
    else:
        necesarios = {nodo.id for nodo in principales}
    entradas_de: dict[str, dict[int, Conexion]] = {}
    for conexion in conexiones_principales:
        entradas_de.setdefault(conexion.destino_id, {})[conexion.puerto] = conexion
    reutilizables = reutilizables or {}
    orden = [
        nodo
        for nodo in _orden_topologico(principales, conexiones_principales)
        if nodo.id in necesarios
    ]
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
                estado=guardado.estado
                if guardado.estado in ("completado", "parcial")
                else "completado",
                motivo=guardado.motivo,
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
            if _directas is not None and nodo.id in _directas:
                # Entrada interna de caja: la tabla ya viene juzgada por
                # el nivel principal; dentro se trabaja tal cual llega.
                tabla_directa = _directas[nodo.id]
                resultado = ResultadoNodo(
                    tabla_directa,
                    (),
                    (),
                    0,
                    nodo.id,
                    filas_entrada=len(tabla_directa.filas),
                    duracion_ms=int((time.perf_counter() - inicio) * 1000),
                )
                resultados[nodo.id] = resultado
                if al_terminar_paso is not None:
                    al_terminar_paso(nodo, resultado, indice, total)
                continue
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
            and resultados[conexiones_entrada[puerto].origen_id].estado
            not in ("completado", "parcial")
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
            entradas.append(
                _tabla_de_salida(
                    resultados[conexion.origen_id],
                    conexion.salida,
                    con_motivo=(
                        nodo.accion == "ver_filas_con_errores" and conexion.salida == "error"
                    ),
                )
            )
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
                    estado=previo.estado
                    if previo.estado in ("completado", "parcial")
                    else "completado",
                    motivo=previo.motivo,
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

        if nodo.tipo == "repetir":
            errores_previos_caja = 0
            for puerto in puertos:
                conexion = conexiones_entrada[puerto]
                previo = resultados[conexion.origen_id]
                errores_previos_caja += previo.errores_previos
                if conexion.salida == "correcta":
                    errores_previos_caja += len(previo.filas_error)
            resultado = _ejecutar_caja(
                nodo,
                entradas,
                puertos,
                nodos,
                conexiones,
                errores_previos=errores_previos_caja,
                debe_detener=debe_detener,
            )
            resultado._duracion_ms = int((time.perf_counter() - inicio) * 1000)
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
        parciales_previos = [
            resultados[conexiones_entrada[puerto].origen_id]
            for puerto in puertos
            if resultados[conexiones_entrada[puerto].origen_id].estado == "parcial"
        ]
        if parciales_previos:
            # Aguas abajo de una caja parcial el resultado también es
            # parcial: nunca se disfraza de completo.
            resultado._estado = "parcial"
            resultado._motivo = parciales_previos[0].motivo
            resultado._avisos = tuple(resultado.avisos) + (
                "Resultado parcial: viene de una repetición que no se "
                "completó para todos los valores.",
            )
        resultados[nodo.id] = resultado
        if al_terminar_paso is not None:
            al_terminar_paso(nodo, resultado, indice, total)
    _reconciliar_errores_previos(resultados, orden, entradas_de, por_id)
    # Solo el alcance ejecutado: lo reutilizado de fuera no se presenta
    # como ejecutado en esta pasada.
    return {nodo_id: resultados[nodo_id] for nodo_id in necesarios if nodo_id in resultados}
