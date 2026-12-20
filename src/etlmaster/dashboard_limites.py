"""Límites honestos declarados del Dashboard (F8 G3, esencia C).

Una sola fuente de verdad: los números se leen de las constantes que
ya aplican cada límite (almacén de pasos, exportación de datos,
paneles), no se copian a mano en textos. Si un número cambia, cambia
en Ayuda, en el aviso en contexto y en el archivo exportado, o la
matriz G3 punto 14 falla.

Matriz G3 p.3 manda el borde: en 200.000 salida entera y total; una
fila por encima, sin elección manda la **muestra guardada declarada**
de 1.000 (ninguna cifra es el total, sin comparación contra la
muestra) y se ofrecen las tres salidas D4 (agregar antes de pintar,
recomendada; muestra declarada; seguir asumiendo la espera donde es
seguro). Corrección QA 0.11.205: a 1.000.001 el cálculo entero tumbó
el servidor, así que «seguir» solo se ofrece hasta el tope seguro
declarado y por encima se dice por qué no, quedando agregar (una
pasada en flujo) y muestra. La pasada en el Windows de Angel sigue
pendiente: la promesa no se cierra sin el peor equipo.
"""

import hashlib
from typing import Any

from etlmaster.dashboard_exportacion_datos import LIMITE_FILAS_DATOS
from etlmaster.dashboard_paneles import MAX_PANELES_PROYECTO, MAX_PIEZAS_PANEL
from etlmaster.ejecucion import (
    FILAS_MUESTRA_ALMACEN,
    MAX_FILAS_PASO_COMPLETO,
    numero_es,
)

# D2: volumen prometido = lo medido dentro de D1 y lo guardado entero.
FILAS_PROMETIDAS = MAX_FILAS_PASO_COMPLETO
# Muestra declarada de la salida D4: repartida por toda la salida,
# nunca las primeras filas; su tamaño es el de la muestra del almacén.
FILAS_MUESTRA_PANEL = FILAS_MUESTRA_ALMACEN
# Dispersión y mapa de puntos: muestra repartida ya aplicada en el
# productor (dashboard_arranque); aquí solo se declara el número.
PUNTOS_MUESTRA_GRAFICO = 1_000
# Histórico F4: fotos de cierre conservadas 13 meses (máx. 200 fotos).
RETENCION_MESES_HISTORICO = 13
MAX_FOTOS_HISTORICO = 200

SALIDAS_LIMITE = ("agregar", "muestra", "seguir")
# Tope seguro de «seguir con todas» (QA 0.11.205 p.7): a 200.001
# seguir dio totales exactos; a 1.000.001 el cálculo entero tumbó el
# servidor. Entre medias no hay medida, así que el tope declarado es
# conservador y por encima quedan agregar y muestra, dicho en llano.
FILAS_SEGUIR_SEGURO = 500_000


def indices_muestra_repartida(total: int, cuantas: int) -> list[int]:
    """Índices de muestra repartida sin alias con datos cíclicos.

    Estratificada: un índice por bloque de ``total/cuantas``, con
    desplazamiento determinista pseudoaleatorio dentro del bloque.
    El paso sistemático fijo aliasaba ciclos (QA 0.11.205 p.6: paso
    200 sobre importe 1-10 y provincia cíclica dio todo Sevilla y
    1 €); el desplazamiento por bloque lo rompe sin perder reparto
    ni determinismo (misma salida, misma muestra).
    """
    if total <= 0 or cuantas <= 0:
        return []
    if cuantas >= total:
        return list(range(total))
    indices = []
    for i in range(cuantas):
        inicio = i * total // cuantas
        fin = (i + 1) * total // cuantas
        ancho = max(fin - inicio, 1)
        semilla = hashlib.sha256(
            f"muestra:{total}:{cuantas}:{i}".encode()).digest()
        indices.append(inicio + int.from_bytes(semilla[:4]) % ancho)
    return indices


def modo_efectivo_limite(num_filas: Any, modo: str | None,
                         origen: str | None = None) -> str | None:
    """Modo que de verdad calcula (matriz p.3/p.7/p.15).

    Dentro del límite no hay modo (salida entera): la elección hecha
    por superar el límite caduca al volver dentro y las cifras
    enteras se restauran (p.15, corrección 4 tras re-QA 0.11.208:
    200.000 exactas quedaban atrapadas en muestra sin salida en
    pantalla). Solo «muestra» elegida desde el aviso de espera larga
    G2 p.9 (``origen="espera"``) sigue valiendo dentro, con su banda
    y su deshacer. Por encima, sin elección manda la muestra
    guardada declarada; «seguir» por encima del tope seguro no se
    ejecuta: cae a muestra declarada y el aviso dice por qué.
    """
    if not supera_limite_filas(num_filas):
        return modo if modo == "muestra" and origen == "espera" else None
    if modo == "agregar":
        return "agregar"
    if modo == "seguir" and int(num_filas or 0) <= FILAS_SEGUIR_SEGURO:
        return "seguir"
    return "muestra"


def seguir_es_seguro(num_filas: Any) -> bool:
    """«Seguir con todas» solo donde no tumba la aplicación (p.7)."""
    try:
        return int(num_filas or 0) <= FILAS_SEGUIR_SEGURO
    except (TypeError, ValueError):
        return False


def salida_limite_valida(valor: Any) -> str | None:
    """Salida D4 elegida, o ``None`` si no hay elección válida."""
    return valor if valor in SALIDAS_LIMITE else None


def supera_limite_filas(num_filas: Any) -> bool:
    """Borde exacto: en el límite entra; una fila por encima declara."""
    try:
        return int(num_filas or 0) > FILAS_PROMETIDAS
    except (TypeError, ValueError):
        return False


def texto_aviso_limite(num_filas: int, salida: str | None = None) -> str:
    """Aviso en llano al superar, con cifra real, límite y salidas.

    ``salida`` es la elección guardada (puede ser ``None``); el texto
    declara el modo efectivo: sin elección, muestra guardada; seguir
    por encima del tope seguro, por qué no y qué queda (p.3/p.7).
    """
    base = (
        f"Esta salida tiene {numero_es(int(num_filas))} filas, por "
        f"encima de las {numero_es(FILAS_PROMETIDAS)} probadas. "
    )
    efectivo = modo_efectivo_limite(num_filas, salida)
    if efectivo == "agregar":
        return base + (
            "Has elegido agregar antes de pintar (recomendada): las "
            "sumas se agrupan por mes y categoría antes de pintar y "
            "el total se conserva; el conteo de filas pasa a contar "
            "grupos y los valores distintos cuentan grupos, no "
            "clientes ni filas. La comparación sigue siendo contra "
            "el mismo periodo anterior, ya agregado: la suma es "
            "comparable porque el total se conserva, pero el conteo "
            "y los distintos no se comparan con filas.")
    if efectivo == "seguir":
        return base + (
            "Has elegido seguir con todas las filas asumiendo la "
            "espera: las cifras son los totales exactos, pero puede "
            "tardar más de lo prometido.")
    muestra = (
        f"muestra guardada declarada de "
        f"{numero_es(FILAS_MUESTRA_PANEL)} filas repartidas de las "
        f"{numero_es(int(num_filas))}: ninguna cifra de la muestra "
        "es el total y no se compara contra la muestra.")
    if salida == "seguir" and not seguir_es_seguro(num_filas):
        return base + (
            f"Seguir con todas no es seguro con "
            f"{numero_es(int(num_filas))} filas: el cálculo entero "
            f"solo se ofrece hasta las "
            f"{numero_es(FILAS_SEGUIR_SEGURO)} filas, porque por "
            "encima puede dejar la aplicación sin responder y "
            "perderías el panel que estás mirando. Quedan agregar "
            "antes de pintar (recomendada, el total se conserva) o "
            f"la {muestra}")
    if salida == "muestra":
        return base + f"Has elegido trabajar con una {muestra}"
    return base + (
        f"Sin elegir otra salida se trabaja con una {muestra} "
        "Puedes agregar antes de pintar (recomendada, el total se "
        "conserva)"
        + (", seguir con todas las filas asumiendo la espera."
           if seguir_es_seguro(num_filas) else
           f"; seguir con todas no es seguro por encima de "
           f"{numero_es(FILAS_SEGUIR_SEGURO)} filas, porque el "
           "cálculo entero puede dejar la aplicación sin "
           "responder."))


def declaracion_limites() -> dict[str, Any]:
    """La casa de los límites en datos, para pantalla y archivo.

    Mismos números que aplica el código, cada uno con su porqué
    (p.1); lo que no se promete se declara con la misma claridad
    que lo prometido (p.18), sin contradecir lo que Ayuda dice de
    «6 · Programar».
    """
    return {
        "filas_prometidas": FILAS_PROMETIDAS,
        "filas_muestra": FILAS_MUESTRA_PANEL,
        "filas_seguir_seguro": FILAS_SEGUIR_SEGURO,
        "filas_exportables": LIMITE_FILAS_DATOS,
        "piezas_por_panel": MAX_PIEZAS_PANEL,
        "paneles_por_proyecto": MAX_PANELES_PROYECTO,
        "historico_meses": RETENCION_MESES_HISTORICO,
        "historico_fotos": MAX_FOTOS_HISTORICO,
        "puntos_muestra_grafico": PUNTOS_MUESTRA_GRAFICO,
        "usuarios_a_la_vez": (
            "En tu equipo, 1 persona. En modo servidor, las cuentas "
            "que haya creado quien administra; no se promete una "
            "cifra de personas a la vez que no se haya medido."
        ),
        "texto": (
            f"Qué promete ETLMaster: panel con salida de hasta "
            f"{numero_es(FILAS_PROMETIDAS)} filas entera y con su "
            "total exacto, porque es lo medido dentro del tiempo "
            "prometido; una fila por encima se avisa con la cifra "
            "real y, sin elegir otra salida, se trabaja con una "
            f"muestra guardada declarada de "
            f"{numero_es(FILAS_MUESTRA_PANEL)} filas repartidas "
            "(ninguna cifra de la muestra es el total, sin "
            "comparación contra la muestra), o puedes agregar "
            "antes de pintar (recomendada: el total se conserva) o "
            f"seguir con todas asumiendo la espera hasta las "
            f"{numero_es(FILAS_SEGUIR_SEGURO)} filas; por encima "
            "seguir no es seguro, porque el cálculo entero puede "
            "dejar la aplicación sin responder, y quedan agregar o "
            f"muestra. Datos exportables hasta "
            f"{numero_es(LIMITE_FILAS_DATOS)} filas, porque es lo "
            "que sale entero en un tiempo razonable (por encima, "
            "el corte se declara en la ventana y en el archivo). "
            f"Hasta {MAX_PIEZAS_PANEL} piezas por panel, porque "
            "más ya no se lee de un vistazo en una pantalla, y "
            f"{MAX_PANELES_PROYECTO} paneles por proyecto, porque "
            "más ya no se encuentra el panel que buscas; la pieza "
            "61 y el panel 21 se rechazan en llano con salida. "
            f"Histórico de fotos conservado "
            f"{RETENCION_MESES_HISTORICO} meses (hasta "
            f"{MAX_FOTOS_HISTORICO} fotos por panel), porque un año "
            "y un mes permite comparar contra el mismo mes del año "
            "pasado sin guardar fotos para siempre; fuera de plazo "
            "la foto ya no está y se dice por qué. En dispersión y "
            f"mapa de puntos, muestra repartida de "
            f"{numero_es(PUNTOS_MUESTRA_GRAFICO)} puntos declarada "
            "con su total verdadero, porque más puntos se tapan "
            "unos a otros y no se distingue nada; con "
            f"{numero_es(PUNTOS_MUESTRA_GRAFICO)} o menos entran "
            "todos. En tu equipo, 1 persona. No se promete: "
            "volumen por encima sin aviso, personas a la vez sin "
            "medir, ni programación automática completa todavía: "
            "«6 · Programar» trae las fuentes necesarias del "
            "proyecto y ejecuta el proyecto entero a su hora con la "
            "aplicación abierta o con el programador en segundo "
            "plano en marcha (el arranque automático al iniciar "
            "sesión llegará con el instalador); si alguna fuente no "
            "llega, no ejecuta ni pisa las últimas cifras, y no "
            "envía nada fuera."
        ),
    }


def _numero(valor: Any) -> float | None:
    """Número de una celda guardada (puede viajar como texto)."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int | float):
        return float(valor)
    if isinstance(valor, str):
        try:
            return float(valor)
        except ValueError:
            pass
        try:
            return float(valor.strip().replace(".", "").replace(",", ".")
                         if "," in valor else valor.strip())
        except ValueError:
            return None
    return None


def claves_y_medidas_agregar(perfil: dict) -> tuple[list[str], list[str]]:
    """Columnas que forman grupo y medidas que se suman al agregar.

    Solo mes y categoría/geografía/booleana forman grupo: un
    identificador o texto libre en la clave apenas agregaría. Es la
    misma firma que usa la caché del agregado en el servicio: si el
    perfil cambia de claves o medidas, es otra agregación.
    """
    columnas = perfil.get("columnas") or []
    temporal = perfil.get("temporal")
    medidas = [
        c["nombre"] for c in columnas
        if c.get("rol") == "numerica" and c.get("agregacion") == "suma"
    ]
    claves = [
        c["nombre"] for c in columnas
        if c["nombre"] == temporal
        or c.get("rol") in ("categorica", "geografica", "booleana")]
    return claves, medidas


def aplicar_salida_limite(
    salida: dict, perfil: dict, modo: str | None,
    filas_iter: Any = None, origen: str | None = None,
) -> tuple[dict, str | None, str | None]:
    """Aplica la salida D4 elegida sobre una salida que supera.

    Args:
        salida: salida final con filas guardadas enteras.
        perfil: perfil ya calculado de la salida entera (para saber
            qué columnas son fecha, medida o categoría).
        modo: elección guardada ``agregar``/``muestra``/``seguir``
            o ``None`` (sin elección manda la muestra, p.3).
        filas_iter: filas enteras en flujo para agregar una salida
            que no se cargó entera (> tope seguro); sin él, agregar
            sobre una muestra cargada se rechaza, no se finge.

    Returns:
        (salida_para_calcular, declaracion, aviso) donde
        ``declaracion`` es el texto que acompaña a cada cifra o
        ``None`` si no hay recorte (seguir seguro / dentro del
        límite: la cifra es el total exacto).

    La muestra es repartida por toda la salida (determinista) y la
    agregación agrupa por mes y por las columnas de categoría,
    sumando las medidas: el total de una suma se conserva y cuadra
    a mano contra el total entero.
    """
    filas = salida.get("filas") or []
    total = int(salida.get("num_filas") or len(filas))
    efectivo = modo_efectivo_limite(total, modo, origen)
    # También dentro del límite: es la salida «muestra» del aviso
    # de espera larga G2 p.9 para una pieza lenta, declarada igual.
    if efectivo not in ("agregar", "muestra"):
        return salida, None, None
    if efectivo == "muestra":
        if salida.get("_muestra_cargada"):
            # Ya solo viajaron las filas de la muestra desde BD
            # (salida > tope seguro): es la muestra, declarada.
            cuantas = len(filas)
            recortada = {**salida, "completo": False,
                         "_limite_modo": "muestra"}
            declaracion = (
                f"Muestra guardada declarada de {numero_es(cuantas)} "
                f"filas repartidas de las {numero_es(total)} de la "
                "salida: esta cifra no es el total y no se compara "
                "contra la muestra.")
            return recortada, declaracion, texto_aviso_limite(
                total, modo)
        cuantas = min(FILAS_MUESTRA_PANEL, len(filas))
        if cuantas >= len(filas):
            return salida, None, None
        muestra = [filas[i] for i in
                   indices_muestra_repartida(len(filas), cuantas)]
        # num_filas sigue siendo el total real de la salida: lo
        # guardado para calcular es la muestra (completo=False) y
        # así lo declaran alerta, detalle y procedencia sin decir
        # que la salida tiene solo las filas de la muestra.
        recortada = {
            **salida,
            "filas": muestra,
            "num_filas": total,
            "completo": False,
            "_limite_modo": "muestra",
            "_total_real": total,
        }
        declaracion = (
            f"Muestra guardada declarada de {numero_es(cuantas)} "
            f"filas repartidas de las {numero_es(total)} de la "
            "salida: esta cifra no es el total y no se compara "
            "contra la muestra."
        )
        return recortada, declaracion, texto_aviso_limite(total, modo)
    # Agregar antes de pintar: un grupo por mes y categoría, medidas
    # sumadas. Sin columna de fecha se agrupa solo por categoría.
    temporal = perfil.get("temporal")
    claves_columna, medidas_lista = claves_y_medidas_agregar(perfil)
    if salida.get("_muestra_cargada") and filas_iter is None:
        raise ValueError(
            "Agregar necesita recorrer la salida entera y esta no "
            "se cargó entera por seguridad: vuelve a intentarlo; "
            "no se agrega sobre la muestra fingiendo el total.")
    # Pasada única en flujo (corrección 4 D-1): a 1.000.001 esta
    # pasada es la única que recorre la salida entera —el servicio
    # cachea el agregado y las piezas lo comparten—, así que el
    # bucle va con locales y sin trabajo por fila que no sume.
    grupos: dict[tuple, dict] = {}
    orden: list[tuple] = []
    numero = _numero
    columnas_salida = [c["nombre"]
                       for c in salida.get("columnas") or []]
    for fila in (filas_iter if filas_iter is not None else filas):
        obtener = fila.get
        clave_lista: list[Any] = []
        for nombre in claves_columna:
            valor = obtener(nombre)
            if nombre == temporal and type(valor) is str \
                    and len(valor) >= 7:
                valor = valor[:7] + "-01"
            clave_lista.append(valor if type(valor) in (
                str, int, float, bool) or valor is None
                else repr(valor))
        clave_t = tuple(clave_lista)
        grupo = grupos.get(clave_t)
        if grupo is None:
            # Solo clave y medidas: el resto (p. ej. un cliente de
            # la primera fila del grupo) no es del grupo y el
            # detalle no lo enseña como si lo fuera (QA p.5).
            grupo = {nombre: obtener(nombre)
                     for nombre in claves_columna}
            if temporal and type(grupo.get(temporal)) is str \
                    and len(grupo[temporal]) >= 7:
                grupo[temporal] = grupo[temporal][:7] + "-01"
            for nombre in columnas_salida:
                grupo.setdefault(nombre, None)
            for nombre in medidas_lista:
                grupo[nombre] = numero(obtener(nombre))
            grupos[clave_t] = grupo
            orden.append(clave_t)
        else:
            for nombre in medidas_lista:
                valor = numero(obtener(nombre))
                if valor is not None:
                    grupo[nombre] = (grupo[nombre] or 0) + valor
    agregadas = [grupos[clave] for clave in orden]
    recortada = {
        **salida,
        "filas": agregadas,
        "num_filas": len(agregadas),
        "completo": True,
        "_limite_modo": "agregar",
        "_total_real": total,
        "_muestra_cargada": False,
    }
    declaracion = (
        f"Agregado antes de pintar: {numero_es(len(agregadas))} "
        f"grupos por mes y categoría de las {numero_es(total)} "
        "filas; las sumas conservan el total exacto, el conteo de "
        "filas cuenta grupos y los valores distintos cuentan "
        f"grupos (como mucho {numero_es(len(agregadas))}), no "
        "clientes ni filas. La comparación es contra el mismo "
        "periodo anterior, ya agregado: la suma es comparable, el "
        "conteo y los distintos no se comparan con filas. El "
        "detalle enseña grupos, sin cliente fingido."
    )
    return recortada, declaracion, texto_aviso_limite(total, "agregar")
