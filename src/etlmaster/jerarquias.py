"""Motor común de recetas, explosión de necesidades y jerarquías.

Los tres pasos de tarea («Coste de una receta o producto», «Qué
necesito fabricar o comprar» y «Organigrama y categorías») comparten
este motor: seguir relaciones padre→hijo nivel a nivel, contar el
componente compartido por cada uso (el «rombo»), parar los ciclos con
el camino en llano y respetar topes de profundidad y de trabajo. Aquí
no hay tablas ni interfaz: entran relaciones y artículos ya validados
por el adaptador de ``nodos`` y salen resultados como datos.

La trazabilidad de lote (grafo en dos sentidos) no está aquí: entra
solo si un caso real la pide.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, localcontext

# Tope de trabajo del motor: relaciones recorridas o nodos visitados.
# Como en unión/parecidos, se para con error en llano antes de colgar.
TOPE_TRABAJO = 2_000_000
PROFUNDIDAD_POR_DEFECTO = 20


def _precision(decimales) -> int:
    """Precisión Decimal que no redondea operandos de más de 28 dígitos.

    Con el contexto por defecto (28 cifras), multiplicar cantidades o
    precios largos redondeaba el coste y la necesidad en silencio.
    """
    digitos = sum(
        len(d.as_tuple().digits) + abs(d.as_tuple().exponent)
        for d in decimales
        if isinstance(d, Decimal)
    )
    return max(60, min(100_000, digitos + 30))


@dataclass(frozen=True)
class Relacion:
    """Una relación padre→hijo con cantidad por unidad del padre.

    Attributes:
        padre: producto, plato o conjunto que lleva al hijo.
        hijo: componente o ingrediente.
        cantidad: cuánto hijo lleva una unidad del padre (> 0).
        unidad: unidad de la cantidad, si se declara.
        merma: porcentaje que se pierde (0 a <100); lo que hay que
            tener es cantidad ÷ (1 − merma/100), declarado, nunca
            escondido en el factor.
        indice: fila de origen, para mandar el error a su fila.
    """

    padre: str
    hijo: str
    cantidad: Decimal
    unidad: str | None = None
    merma: Decimal = Decimal(0)
    indice: int = 0

    @property
    def cantidad_bruta(self) -> Decimal:
        """Cantidad a tener contando la merma declarada."""
        if not self.merma:
            return self.cantidad
        with localcontext() as contexto:
            contexto.prec = _precision([self.cantidad, self.merma])
            return self.cantidad / (Decimal(1) - self.merma / Decimal(100))


@dataclass(frozen=True)
class Articulo:
    """Ficha de un artículo: precio, unidad, coste propio y almacén.

    Attributes:
        nombre: nombre del artículo.
        precio: precio de compra por unidad, si se compra.
        unidad: unidad en la que van precio, almacén y coste propio
            (y la de salida si se fabrica con receta).
        coste_propio: coste añadido por unidad al fabricarlo (mano
            de obra del nivel), declarado aparte.
        almacen: existencias, si se declaran.
        indice: fila de origen.
    """

    nombre: str
    precio: Decimal | None = None
    unidad: str | None = None
    coste_propio: Decimal = Decimal(0)
    almacen: Decimal | None = None
    indice: int = 0


@dataclass
class ResultadoCoste:
    """Coste unitario calculado de un producto."""

    producto: str
    coste_total: Decimal | None
    coste_ingredientes: Decimal = Decimal(0)
    coste_semielaborados: Decimal = Decimal(0)
    coste_propio: Decimal = Decimal(0)
    ingredientes: set[str] = field(default_factory=set)
    sin_precio: set[str] = field(default_factory=set)
    estado: str = "completo"
    motivo: str = ""
    altura: int = 0


@dataclass
class ResultadoExplosion:
    """Necesidad de un nodo al explotar un pedido."""

    pieza: str
    necesidad_bruta: Decimal
    en_almacen: Decimal | None
    a_comprar_o_fabricar: Decimal
    unidad: str | None
    viene_de: list[str] = field(default_factory=list)
    se_fabrica: bool = False
    huerfana: bool = False
    precio: Decimal | None = None


# Convierte una cantidad entre unidades declaradas; lanza ValueError
# en llano si no se puede (familias distintas o sin declarar).
ConversorUnidades = Callable[[Decimal, str | None, str | None, str], Decimal]


class ErrorJerarquia(ValueError):
    """Error en llano del motor (ciclo, tope, profundidad)."""


def hijos_por_padre(relaciones: list[Relacion]) -> dict[str, list[Relacion]]:
    """Relaciones agrupadas por padre, en orden de llegada."""
    hijos: dict[str, list[Relacion]] = {}
    for relacion in relaciones:
        hijos.setdefault(relacion.padre, []).append(relacion)
    return hijos


def detectar_ciclos(relaciones: list[Relacion]) -> list[list[str]]:
    """Ciclos del grafo, cada uno como camino cerrado [A, B, A].

    Un ciclo se detecta una vez aunque se llegue a él por varios
    caminos; el padre de sí mismo es el ciclo [A, A]. Recorrido
    iterativo: una cadena larguísima no agota la pila.
    """
    hijos = hijos_por_padre(relaciones)
    ciclos: list[list[str]] = []
    vistos: set[tuple[str, ...]] = set()
    estado: dict[str, int] = {}  # 1 = en el camino, 2 = terminado
    for raiz in hijos:
        if estado.get(raiz) is not None:
            continue
        camino: list[str] = []
        pila: list[tuple[str, int]] = [(raiz, 0)]
        while pila:
            nodo, indice = pila[-1]
            if indice == 0:
                estado[nodo] = 1
                camino.append(nodo)
            relaciones_hijo = hijos.get(nodo, [])
            if indice < len(relaciones_hijo):
                pila[-1] = (nodo, indice + 1)
                hijo = relaciones_hijo[indice].hijo
                if estado.get(hijo) == 1:
                    inicio = camino.index(hijo)
                    ciclo = camino[inicio:] + [hijo]
                    nucleo = ciclo[:-1]
                    menor = nucleo.index(min(nucleo))
                    clave = tuple(nucleo[menor:] + nucleo[:menor])
                    if clave not in vistos:
                        vistos.add(clave)
                        ciclos.append(ciclo)
                elif estado.get(hijo) is None:
                    pila.append((hijo, 0))
            else:
                pila.pop()
                camino.pop()
                estado[nodo] = 2
    return ciclos


def nodos_en_ciclo(ciclos: list[list[str]]) -> set[str]:
    """Nodos que forman parte de algún ciclo."""
    return {nodo for ciclo in ciclos for nodo in ciclo}


def camino_en_llano(ciclo: list[str]) -> str:
    """«Salsa › Base › Salsa» para el mensaje de error."""
    return " › ".join(ciclo)


class MotorCoste:
    """Coste unitario recursivo con rombo contado por uso.

    El coste unitario de cada nodo se calcula una vez (memoria), pero
    se multiplica por la cantidad de cada uso: si dos padres llevan
    el mismo componente, su coste entra por los dos caminos.
    """

    def __init__(
        self,
        relaciones: list[Relacion],
        articulos: dict[str, Articulo],
        *,
        manda: str,
        convertir: ConversorUnidades,
        profundidad_maxima_: int = PROFUNDIDAD_POR_DEFECTO,
    ) -> None:
        """Prepara el motor.

        Args:
            relaciones: relaciones válidas padre→hijo.
            articulos: fichas por nombre.
            manda: «calculado» (la receta manda si existe) o
                «comprado» (el precio de compra manda si existe);
                nunca se suman los dos.
            convertir: conversor de cantidades entre unidades.
            profundidad_maxima_: tope de niveles.
        """
        self._hijos = hijos_por_padre(relaciones)
        self._relaciones = relaciones
        self._articulos = articulos
        self._manda = manda
        self._convertir = convertir
        self._tope = profundidad_maxima_
        self._memoria: dict[str, ResultadoCoste] = {}
        self._trabajo = 0
        # Relaciones cuya unidad no encaja: fila de error con motivo.
        self.errores_relacion: dict[int, str] = {}
        # Semielaborados con precio y receta a la vez (doble conteo
        # evitado según lo que manda).
        self.con_precio_y_receta: set[str] = set()
        self.comprados_sin_precio: set[str] = set()

    def coste(self, producto: str) -> ResultadoCoste:
        """Coste unitario de un producto, con su desglose directo."""
        decimales = [r.cantidad for r in self._relaciones] + [
            valor
            for articulo in self._articulos.values()
            for valor in (articulo.precio, articulo.coste_propio)
            if valor is not None
        ]
        with localcontext() as contexto:
            contexto.prec = _precision(decimales) * 2
            return self._coste(producto, [])

    def _coste(self, nodo: str, camino: list[str]) -> ResultadoCoste:
        if nodo in self._memoria:
            guardado = self._memoria[nodo]
            if len(camino) + guardado.altura > self._tope:
                return ResultadoCoste(
                    nodo,
                    None,
                    estado="demasiado profundo",
                    motivo=(
                        f"«{camino[0] if camino else nodo}» cuelga más de "
                        f"{self._tope} niveles: revisa si hay un ciclo o "
                        "sube la profundidad máxima."
                    ),
                    altura=guardado.altura,
                )
            return guardado
        self._trabajo += 1
        if self._trabajo > TOPE_TRABAJO:
            raise ErrorJerarquia(
                "El cálculo pasa de 2.000.000 de pasos de receta: "
                "revisa si hay un ciclo o una receta desbocada."
            )
        if len(camino) > self._tope:
            resultado = ResultadoCoste(
                nodo,
                None,
                estado="demasiado profundo",
                motivo=(
                    f"«{camino[0]}» cuelga más de {self._tope} niveles: "
                    "revisa si hay un ciclo o sube la profundidad máxima."
                ),
            )
            self._memoria[nodo] = resultado
            return resultado
        articulo = self._articulos.get(nodo)
        relaciones = self._hijos.get(nodo, [])
        precio = articulo.precio if articulo else None
        if relaciones and precio is not None:
            self.con_precio_y_receta.add(nodo)
        usa_receta = bool(relaciones) and (self._manda == "calculado" or precio is None)
        if relaciones and self._manda == "comprado" and precio is None:
            self.comprados_sin_precio.add(nodo)
        if not usa_receta:
            if precio is None:
                estado = "sin escandallo ni precio" if not relaciones else "sin precio"
                resultado = ResultadoCoste(
                    nodo,
                    None,
                    ingredientes={nodo},
                    sin_precio={nodo},
                    estado=estado,
                    motivo=f"«{nodo}» no tiene precio ni receta: su coste no se inventa.",
                )
            else:
                resultado = ResultadoCoste(
                    nodo, precio, coste_ingredientes=precio, ingredientes={nodo}
                )
            self._memoria[nodo] = resultado
            return resultado

        altura = 0
        coste_ingredientes = Decimal(0)
        coste_semielaborados = Decimal(0)
        ingredientes: set[str] = set()
        sin_precio: set[str] = set()
        parcial = False
        for relacion in relaciones:
            hijo = self._coste(relacion.hijo, camino + [nodo])
            altura = max(altura, 1 + hijo.altura)
            ingredientes |= hijo.ingredientes
            sin_precio |= hijo.sin_precio
            if hijo.estado == "parcial":
                parcial = True
            if hijo.coste_total is None:
                parcial = True
                continue
            articulo_hijo = self._articulos.get(relacion.hijo)
            unidad_hijo = articulo_hijo.unidad if articulo_hijo else None
            try:
                cantidad = self._convertir(
                    relacion.cantidad_bruta,
                    relacion.unidad,
                    unidad_hijo,
                    f"«{relacion.padre}» lleva «{relacion.hijo}»",
                )
            except ValueError as error:
                self.errores_relacion[relacion.indice] = str(error)
                sin_precio.add(relacion.hijo)
                parcial = True
                continue
            importe = cantidad * hijo.coste_total
            if self._hijos.get(relacion.hijo) and not (
                self._manda == "comprado"
                and articulo_hijo is not None
                and articulo_hijo.precio is not None
            ):
                coste_semielaborados += importe
            else:
                coste_ingredientes += importe
        coste_propio = articulo.coste_propio if articulo else Decimal(0)
        total = coste_ingredientes + coste_semielaborados + coste_propio
        resultado = ResultadoCoste(
            nodo,
            total,
            coste_ingredientes=coste_ingredientes,
            coste_semielaborados=coste_semielaborados,
            coste_propio=coste_propio,
            ingredientes=ingredientes,
            sin_precio=sin_precio,
            estado="parcial" if parcial else "completo",
            motivo=(
                "Faltan precios de: " + ", ".join(sorted(sin_precio)) + "."
                if parcial and sin_precio
                else ""
            ),
            altura=altura,
        )
        self._memoria[nodo] = resultado
        return resultado


def explotar(
    relaciones: list[Relacion],
    articulos: dict[str, Articulo],
    *,
    producto: str,
    cantidad_pedida: Decimal,
    unidad_pedida: str | None,
    descontar_almacen: bool,
    convertir: ConversorUnidades,
    profundidad_maxima_: int = PROFUNDIDAD_POR_DEFECTO,
) -> tuple[list[ResultadoExplosion], dict[int, str]]:
    """Explota un pedido (ver ``_explotar``) con Decimal exacto."""
    decimales = (
        [cantidad_pedida]
        + [r.cantidad for r in relaciones]
        + [articulo.almacen for articulo in articulos.values() if articulo.almacen is not None]
    )
    with localcontext() as contexto:
        contexto.prec = _precision(decimales) * 2
        return _explotar(
            relaciones,
            articulos,
            producto=producto,
            cantidad_pedida=cantidad_pedida,
            unidad_pedida=unidad_pedida,
            descontar_almacen=descontar_almacen,
            convertir=convertir,
            profundidad_maxima_=profundidad_maxima_,
        )


def _explotar(
    relaciones: list[Relacion],
    articulos: dict[str, Articulo],
    *,
    producto: str,
    cantidad_pedida: Decimal,
    unidad_pedida: str | None,
    descontar_almacen: bool,
    convertir: ConversorUnidades,
    profundidad_maxima_: int = PROFUNDIDAD_POR_DEFECTO,
) -> tuple[list[ResultadoExplosion], dict[int, str]]:
    """Explota un pedido hasta pieza comprada, con neto de almacén.

    La demanda se propaga agregada nivel a nivel (orden topológico):
    el componente compartido suma lo que le piden todos sus padres
    (rombo por uso) sin explotar camino a camino. El almacén de un
    semielaborado descuenta antes de fabricar más, así sus piezas
    solo se piden por lo que falta fabricar. Esto es explosión de
    necesidades, no MRP: sin plazos, capacidad ni lote mínimo.

    Returns:
        (resultados por nodo demandado en orden de primera demanda,
        errores de unidad por índice de relación).

    Raises:
        ErrorJerarquia: ciclo alcanzable, profundidad o tope.
    """
    hijos = hijos_por_padre(relaciones)
    # Alcanzables desde el producto y orden topológico (padres antes
    # que hijos) con detección de ciclo en el camino.
    orden: list[str] = []
    estado: dict[str, int] = {}

    def visitar(nodo: str, camino: list[str]) -> None:
        estado[nodo] = 1
        camino.append(nodo)
        if len(camino) - 1 > profundidad_maxima_:
            raise ErrorJerarquia(
                f"«{producto}» cuelga más de {profundidad_maxima_} niveles: "
                "revisa si hay un ciclo o sube la profundidad máxima del paso."
            )
        for relacion in hijos.get(nodo, []):
            hijo = relacion.hijo
            if estado.get(hijo) == 1:
                inicio = camino.index(hijo)
                ciclo = camino[inicio:] + [hijo]
                raise ErrorJerarquia(
                    "Hay un ciclo en la lista de materiales: "
                    + camino_en_llano(ciclo)
                    + ". Un producto no puede contenerse a sí mismo."
                )
            if estado.get(hijo) is None:
                visitar(hijo, camino)
        camino.pop()
        estado[nodo] = 2
        orden.append(nodo)

    visitar(producto, [])
    orden.reverse()  # padres antes que hijos
    # Salida por nivel y orden de aparición en la lista, no al revés
    # del recorrido: primero lo que cuelga del producto, luego sus
    # piezas, en el orden en que la persona las escribió.
    aparicion: dict[str, int] = {producto: 0}
    for relacion in relaciones:
        for nodo in (relacion.padre, relacion.hijo):
            aparicion.setdefault(nodo, len(aparicion))
    nivel: dict[str, int] = {producto: 0}
    for nodo in orden:
        for relacion in hijos.get(nodo, []):
            nivel[relacion.hijo] = max(nivel.get(relacion.hijo, 0), nivel.get(nodo, 0) + 1)
    orden.sort(key=lambda nodo: (nivel.get(nodo, 0), aparicion.get(nodo, 0)))

    unidad_relacion: dict[str, str] = {}
    for relacion in relaciones:
        if relacion.unidad:
            unidad_relacion.setdefault(relacion.hijo, relacion.unidad)

    def unidad_canonica(nodo: str) -> str | None:
        articulo = articulos.get(nodo)
        if articulo and articulo.unidad:
            return articulo.unidad
        return unidad_relacion.get(nodo)

    errores: dict[int, str] = {}
    demanda: dict[str, Decimal] = {}
    viene_de: dict[str, list[str]] = {}
    unidad_raiz = unidad_canonica(producto)
    demanda[producto] = convertir(
        cantidad_pedida,
        unidad_pedida or unidad_raiz,
        unidad_raiz,
        f"el pedido de «{producto}»",
    )
    resultados: dict[str, ResultadoExplosion] = {}
    trabajo = 0
    for nodo in orden:
        bruta = demanda.get(nodo, Decimal(0))
        if not bruta and nodo != producto:
            continue
        articulo = articulos.get(nodo)
        almacen = articulo.almacen if articulo else None
        en_almacen = almacen if articulo else None
        if articulo is not None and almacen is None:
            en_almacen = Decimal(0)
        neto = bruta
        if descontar_almacen and en_almacen:
            neto = max(Decimal(0), bruta - en_almacen)
        se_fabrica = bool(hijos.get(nodo))
        resultados[nodo] = ResultadoExplosion(
            pieza=nodo,
            necesidad_bruta=bruta,
            en_almacen=en_almacen,
            a_comprar_o_fabricar=neto,
            unidad=unidad_canonica(nodo),
            viene_de=viene_de.get(nodo, []),
            se_fabrica=se_fabrica,
            huerfana=articulo is None and not se_fabrica,
            precio=articulo.precio if articulo else None,
        )
        if not se_fabrica or not neto:
            continue
        for relacion in hijos[nodo]:
            trabajo += 1
            if trabajo > TOPE_TRABAJO:
                raise ErrorJerarquia(
                    "La explosión pasa de 2.000.000 de relaciones: "
                    "revisa si hay un ciclo o una lista desbocada."
                )
            try:
                cantidad = convertir(
                    relacion.cantidad_bruta * neto,
                    relacion.unidad,
                    unidad_canonica(relacion.hijo),
                    f"«{relacion.padre}» lleva «{relacion.hijo}»",
                )
            except ValueError as error:
                errores[relacion.indice] = str(error)
                continue
            demanda[relacion.hijo] = demanda.get(relacion.hijo, Decimal(0)) + cantidad
            padres = viene_de.setdefault(relacion.hijo, [])
            if nodo not in padres:
                padres.append(nodo)
    # Orden de primera demanda: raíz primero, luego por nivel.
    return [resultados[nodo] for nodo in orden if nodo in resultados], errores
