"""Imagen PNG del panel como documento en claro (F5 Grupo 3, D5 A).

Escritor puro: viste la foto de exportación G1 tal cual, sin
recalcular ninguna cifra ni redeclara recorte o frescura por otro
camino. No es una captura de la ventana: el panel entero se
recompone como documento en claro (fondo papel, tinta oscura,
todas las piezas aunque en pantalla haya scroll), con cabecera,
pie de procedencia entero y una sola imagen alta de 1.600 px,
legible pegada en un correo. Los gráficos llegan como imagen PNG
del cliente capturada en claro (D4 A con la precisión D5) y solo
se incrustan; título, resumen, leyenda con valores y pie los
escribe este módulo desde la foto. Sin imagen válida la pieza
entra con su leyenda exacta y la declaración de que va sin imagen:
nunca hueco mudo ni gráfico oscuro sobre papel.

Sin dependencias nuevas: PNG con la stdlib (trozos
IHDR/pHYs/IDAT/IEND, sin metadatos de texto: ni título ni
personales viajan en metadatos) y rasterizado con ``numpy``, ya
dependencia base. El texto se dibuja con el atlas de glifos
versionado ``activos/fuente-documento-png.bin`` (DejaVu Sans,
licencia en ``activos/LICENCIA-DEJAVU.txt``, huella en el
manifiesto vendor), nunca con fuentes del sistema. Un carácter
fuera del juego del atlas (emoji, chino) rechaza en llano
nombrando dónde está, como el WinAnsi del PDF; los símbolos
conocidos de la foto se dicen en llano con la misma tabla.
"""
import struct
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from .dashboard_exportacion_pdf import (
    _leyenda_grafico,
    _llano,
    _numero,
    _titulo_pieza,
    _valor_celda,
    decodificar_png,
)

ANCHO = 1600            # legible en correo a mitad de ancho
MARGEN = 64
ANCHO_UTIL = ANCHO - 2 * MARGEN
ALTO_MAXIMO = 20_000    # tope declarado: más, rechaza y sugiere PDF
FORMATO = "documento PNG"

PAPEL = (251, 251, 249)
TARJETA = (255, 255, 255)
TINTA = (28, 41, 48)
SUAVE = (84, 107, 115)
ACENTO = (13, 125, 135)
BORDE = (207, 217, 219)
FONDO_AVISO = (255, 242, 214)
BORDE_AVISO = (224, 168, 31)
NIVELES = {
    "verde": (28, 122, 61),
    "ambar": (158, 107, 13),
    "rojo": (179, 38, 31),
}
_FILAS_TABLA_IMAGEN = 12

_RUTA_ATLAS = (Path(__file__).with_name("activos")
               / "fuente-documento-png.bin")


# ------------------------------------------------------------- fuente

class _Fuente:
    """Atlas de glifos cp1252 regular/negrita rasterizado a 48 px."""

    def __init__(self, datos: bytes):
        if datos[:8] != b"ETLPNGF1":
            raise ValueError("atlas no reconocido")
        cursor = 8
        self.tamano_base, num = struct.unpack(
            ">HH", datos[cursor:cursor + 4])
        cursor += 4
        caracteres = []
        for _ in range(num):
            caracteres.append(chr(struct.unpack(
                ">H", datos[cursor:cursor + 2])[0]))
            cursor += 2
        self.pesos: list[dict[str, tuple]] = []
        for _peso in range(2):
            cursor += 4  # ascendente/descendente, no hacen falta
            glifos = {}
            for caracter in caracteres:
                avance, x0, y0, ancho, alto = struct.unpack(
                    ">BbbBB", datos[cursor:cursor + 5])
                cursor += 5
                alfa = None
                if ancho and alto:
                    alfa = np.frombuffer(
                        datos[cursor:cursor + ancho * alto],
                        dtype=np.uint8).reshape(alto, ancho).copy()
                    cursor += ancho * alto
                glifos[caracter] = (avance, x0, y0, alfa)
            self.pesos.append(glifos)
        self._cache: dict[tuple, Any] = {}

    def ancho_texto(self, texto: str, tamano: float,
                    negrita: bool = False) -> float:
        glifos = self.pesos[1 if negrita else 0]
        escala = tamano / self.tamano_base
        return sum(glifos.get(c, glifos[" "])[0] for c in texto) * escala

    def _glifo_escalado(self, caracter: str, tamano: float,
                        negrita: bool):
        clave = (caracter, tamano, negrita)
        if clave in self._cache:
            return self._cache[clave]
        glifos = self.pesos[1 if negrita else 0]
        avance, x0, y0, alfa = glifos.get(caracter, glifos[" "])
        escala = tamano / self.tamano_base
        escalado = None
        if alfa is not None:
            alto2 = max(1, round(alfa.shape[0] * escala))
            ancho2 = max(1, round(alfa.shape[1] * escala))
            escalado = _escalar_bilineal(
                alfa.astype(np.float32), ancho2, alto2)
        resultado = (avance * escala, x0 * escala, y0 * escala,
                     escalado)
        self._cache[clave] = resultado
        return resultado

    def dibujar(self, lienzo: np.ndarray, x: float, y: float,
                texto: str, tamano: float, negrita: bool,
                color: tuple) -> None:
        """Texto con la esquina superior izquierda de la línea en x,y."""
        cursor = x
        tinta = np.array(color, dtype=np.float32)
        for caracter in texto:
            avance, x0, y0, alfa = self._glifo_escalado(
                caracter, tamano, negrita)
            if alfa is not None:
                gx = round(cursor + x0)
                gy = round(y + y0)
                alto, ancho = alfa.shape
                x_ini, y_ini = max(gx, 0), max(gy, 0)
                x_fin = min(gx + ancho, lienzo.shape[1])
                y_fin = min(gy + alto, lienzo.shape[0])
                if x_fin > x_ini and y_fin > y_ini:
                    trozo = alfa[y_ini - gy:y_fin - gy,
                                 x_ini - gx:x_fin - gx]
                    mezcla = (trozo / 255.0)[..., None]
                    region = lienzo[y_ini:y_fin, x_ini:x_fin]
                    lienzo[y_ini:y_fin, x_ini:x_fin] = (
                        tinta * mezcla
                        + region.astype(np.float32) * (1 - mezcla)
                    ).astype(np.uint8)
            cursor += avance


@lru_cache(maxsize=1)
def _fuente() -> _Fuente:
    try:
        crudo = zlib.decompress(_RUTA_ATLAS.read_bytes())
        return _Fuente(crudo)
    except (OSError, zlib.error, struct.error, ValueError,
            IndexError) as error:
        raise ValueError(
            "No se ha podido generar la imagen PNG: falta un "
            "activo interno del programa o está dañado. No se ha "
            "generado nada; exporta el PDF mientras tanto y "
            "reinstala ETLMaster si se repite.") from error


def _escalar_bilineal(matriz: np.ndarray, ancho2: int,
                      alto2: int) -> np.ndarray:
    alto, ancho = matriz.shape[:2]
    ys = np.clip((np.arange(alto2) + 0.5) * alto / alto2 - 0.5,
                 0, alto - 1)
    xs = np.clip((np.arange(ancho2) + 0.5) * ancho / ancho2 - 0.5,
                 0, ancho - 1)
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    y1 = np.minimum(y0 + 1, alto - 1)
    x1 = np.minimum(x0 + 1, ancho - 1)
    fy = (ys - y0).astype(np.float32)
    fx = (xs - x0).astype(np.float32)
    if matriz.ndim == 3:
        fy = fy[:, None, None]
        fx = fx[None, :, None]
    else:
        fy = fy[:, None]
        fx = fx[None, :]
    arriba = matriz[y0][:, x0] * (1 - fx) + matriz[y0][:, x1] * fx
    abajo = matriz[y1][:, x0] * (1 - fx) + matriz[y1][:, x1] * fx
    return arriba * (1 - fy) + abajo * fy


def _envolver(fuente: _Fuente, texto: str, ancho: float,
              tamano: float, negrita: bool = False) -> list[str]:
    """Parte un texto en líneas que caben en ``ancho`` píxeles.

    Medida real del atlas; palabra más larga que la línea se parte
    por caracteres: ningún texto se trunca en silencio.
    """
    lineas: list[str] = []
    for parrafo in str(texto).split("\n"):
        palabras = parrafo.split()
        if not palabras:
            lineas.append("")
            continue
        actual = ""
        for palabra in palabras:
            while fuente.ancho_texto(palabra, tamano, negrita) > ancho:
                corte = max(1, len(palabra) - 1)
                while corte > 1 and fuente.ancho_texto(
                        palabra[:corte], tamano, negrita) > ancho:
                    corte -= 1
                if actual:
                    lineas.append(actual)
                    actual = ""
                lineas.append(palabra[:corte])
                palabra = palabra[corte:]
            if not actual:
                actual = palabra
            elif fuente.ancho_texto(
                    actual + " " + palabra, tamano, negrita) <= ancho:
                actual += " " + palabra
            else:
                lineas.append(actual)
                actual = palabra
        if actual:
            lineas.append(actual)
    return lineas or [""]


# -------------------------------------------------------------- cajas

class _Caja:
    """Caja del documento: elementos preenvueltos a su ancho."""

    def __init__(self, fuente: _Fuente, fraccion: float):
        self.fuente = fuente
        self.fraccion = fraccion
        self.elementos: list[tuple] = []
        self.fondo = TARJETA
        self.borde = BORDE

    @property
    def alto(self) -> float:
        return 36 + sum(elemento[-1] for elemento in self.elementos)

    def linea(self, texto: str, ancho: float, tamano: float = 25,
              negrita: bool = False, color=TINTA) -> None:
        interlineado = tamano + 9
        for parte in _envolver(self.fuente, texto, ancho - 40,
                               tamano, negrita):
            self.elementos.append(
                ("linea", parte, tamano, negrita, color, interlineado))

    def espacio(self, alto: float) -> None:
        self.elementos.append(("espacio", alto))

    def imagen(self, imagen: tuple, ancho: float, alto: float) -> None:
        self.elementos.append(("imagen", imagen, ancho, alto + 8))


def _caja_pieza(fuente: _Fuente, foto: dict, pieza: dict,
                ancho: float, imagenes: dict[str, tuple | None],
                descartadas: set[str]) -> _Caja:
    posicion = pieza.get("posicion") or {}
    fraccion = min(max((posicion.get("ancho") or 4) / 12, 2 / 12), 1.0)
    caja = _Caja(fuente, fraccion)
    datos = pieza.get("datos") or {}
    tipo = pieza.get("tipo")
    caja.linea(_titulo_pieza(pieza, FORMATO), ancho, 27, True, ACENTO)
    if pieza.get("aviso_en_su_hueco"):
        caja.fondo = FONDO_AVISO
        caja.borde = BORDE_AVISO
        caja.linea("Aviso: " + _llano(pieza["aviso_en_su_hueco"],
                                      "el aviso de una pieza", FORMATO),
                   ancho, 25, True)
        return caja
    if tipo == "indicador" or datos.get("valor") is not None:
        cifra = pieza.get("cifra") or {}
        valor = cifra.get("valor_formateado") or datos.get(
            "valor_formateado")
        if valor is None and datos.get("valor") is not None:
            valor = _numero(datos["valor"], datos.get("decimales") or 0)
        caja.linea(_llano(valor if valor is not None else "Sin cifra",
                          "la cifra de un indicador", FORMATO),
                   ancho, 54, True)
        etiqueta = cifra.get("etiqueta") or datos.get("etiqueta")
        if etiqueta:
            caja.linea(_llano(etiqueta, "la etiqueta de un indicador",
                              FORMATO), ancho, 23, color=SUAVE)
        comparacion = cifra.get("comparacion") or datos.get("comparacion")
        if comparacion:
            texto = comparacion.get("variacion_formateada") or ""
            if comparacion.get("etiqueta"):
                texto += " " + comparacion["etiqueta"]
            if comparacion.get("valor_anterior") is not None:
                anterior = _numero(
                    comparacion["valor_anterior"],
                    cifra.get("decimales") or datos.get("decimales") or 0)
                if (cifra.get("moneda") or datos.get("moneda")) == "EUR":
                    anterior += " €"
                texto += f" (antes: {anterior})"
            if texto.strip():
                caja.linea(_llano(texto.strip(),
                                  "la comparación de un indicador",
                                  FORMATO), ancho, 23, color=SUAVE)
        semaforo = datos.get("semaforo")
        if semaforo:
            nivel = str(semaforo.get("nivel") or "")
            palabra = {"verde": "Verde", "ambar": "Ámbar",
                       "rojo": "Rojo"}.get(nivel, nivel)
            caja.linea(_llano(f"Semáforo: {palabra}",
                              "el semáforo de un indicador", FORMATO),
                       ancho, 23, True, NIVELES.get(nivel, TINTA))
        if datos.get("resumen"):
            caja.linea(_llano(datos["resumen"],
                              "el resumen de un indicador", FORMATO),
                       ancho, 23, color=SUAVE)
    elif tipo == "grafico" or datos.get("puntos") is not None:
        imagen = imagenes.get(pieza["id"])
        if imagen:
            img_ancho, img_alto, _rgb = imagen
            ancho_img = ancho - 40
            alto_img = min(400.0, ancho_img * img_alto / max(img_ancho, 1))
            if alto_img >= 400.0:
                ancho_img = alto_img * img_ancho / max(img_alto, 1)
            caja.imagen(imagen, ancho_img, alto_img)
        resumen = (datos.get("extras") or {}).get("resumen_corto") \
            or datos.get("resumen")
        if resumen:
            caja.linea(_llano(resumen, "el resumen de un gráfico",
                              FORMATO), ancho, 23, color=SUAVE)
        leyenda = _leyenda_grafico(pieza, FORMATO)
        if leyenda:
            caja.linea("Leyenda con valores: " + " · ".join(leyenda),
                       ancho, 23)
        if not imagen:
            if pieza["id"] in descartadas:
                caja.linea(
                    "La imagen de este gráfico no se ha podido "
                    "incrustar (no era una imagen válida o la pieza "
                    "agrupa una columna personal oculta o en pantalla "
                    "enseña el reparto completo sin el cruce "
                    "puesto); van sus cifras exactas en la leyenda.",
                    ancho, 23, color=SUAVE)
            else:
                caja.linea(
                    "Sin imagen de este gráfico en el documento; "
                    "van sus cifras exactas en la leyenda.",
                    ancho, 23, color=SUAVE)
    elif tipo == "alerta" or datos.get("mensaje"):
        nivel = str(datos.get("nivel") or "ambar")
        palabra = {"verde": "Verde", "ambar": "Ámbar",
                   "rojo": "Rojo"}.get(nivel, nivel)
        caja.fondo = FONDO_AVISO if nivel != "verde" else TARJETA
        caja.borde = NIVELES.get(nivel, BORDE_AVISO)
        caja.linea(_llano(f"{palabra} · {datos.get('mensaje') or ''}",
                          "el mensaje de una alerta", FORMATO),
                   ancho, 26, True, NIVELES.get(nivel, TINTA))
        if datos.get("detalle"):
            caja.linea(_llano(datos["detalle"],
                              "el detalle de una alerta", FORMATO),
                       ancho, 25)
        if datos.get("valor") is not None:
            texto = f"Valor: {_valor_celda(datos['valor'])}"
            if datos.get("umbral") is not None:
                texto += f" · Umbral: {_valor_celda(datos['umbral'])}"
            caja.linea(texto, ancho, 23, color=SUAVE)
    elif tipo == "texto" or datos.get("texto"):
        caja.linea(_llano(datos.get("texto") or "",
                          "el texto de una pieza", FORMATO), ancho, 26)
    elif tipo == "tabla" or datos.get("filas") is not None:
        if datos.get("resumen"):
            caja.linea(_llano(datos["resumen"],
                              "el resumen de una tabla", FORMATO),
                       ancho, 23, color=SUAVE)
        detalle = foto.get("detalle") or {}
        if detalle.get("pieza_id") == pieza["id"] \
                and detalle.get("declaracion"):
            caja.linea(_llano(detalle["declaracion"],
                              "la declaración del detalle", FORMATO),
                       ancho, 24)
            if detalle.get("suma_medida") is not None:
                medida = detalle.get("medida_llana") or detalle.get(
                    "medida") or "la medida"
                suma = _numero(
                    detalle["suma_medida"],
                    0 if float(detalle["suma_medida"]).is_integer()
                    else 2)
                if detalle.get("formato") == "moneda":
                    suma += " €"
                caja.linea(_llano(
                    f"Suma de {medida} sobre todas las filas "
                    f"filtradas: {suma}.", "la suma del detalle",
                    FORMATO), ancho, 24, True)
            caja.linea("En la imagen el detalle va declarado, sin "
                       "filas; las filas de la muestra van en el "
                       "anexo del PDF.", ancho, 23, color=SUAVE)
        else:
            columnas = [c.get("nombre") for c in
                        datos.get("columnas") or []]
            filas = datos.get("filas") or []
            for fila in filas[:_FILAS_TABLA_IMAGEN]:
                if isinstance(fila, dict):
                    texto = " · ".join(
                        f"{nombre}: {_valor_celda(fila.get(nombre))}"
                        for nombre in columnas)
                    caja.linea(_llano(texto, "una fila de tabla",
                                      FORMATO), ancho, 23)
            if len(filas) > _FILAS_TABLA_IMAGEN:
                caja.linea(
                    f"Y {_numero(len(filas) - _FILAS_TABLA_IMAGEN)} "
                    "filas más de esta tabla que no van en la "
                    "imagen; la tabla entera de la foto va en el "
                    "anexo del PDF.", ancho, 23, color=SUAVE)
            if not filas:
                caja.linea("Sin filas que enseñar.", ancho, 23,
                           color=SUAVE)
    elif tipo == "filtro":
        caja.linea(_llano(datos.get("texto") or datos.get("resumen")
                          or "Filtro puesto en la vista.",
                          "un filtro del panel", FORMATO), ancho, 25)
    else:
        texto = datos.get("resumen") or datos.get("texto") or \
            "Pieza sin cifra única que congelar; su procedencia va " \
            "en el pie de la imagen."
        caja.linea(_llano(texto, "el resumen de una pieza", FORMATO),
                   ancho, 25)
    if pieza.get("declaracion"):
        caja.linea(_llano(pieza["declaracion"],
                          "la declaración de una pieza", FORMATO),
                   ancho, 22, color=SUAVE)
    alcance = foto.get("alcance") or {}
    if alcance.get("tipo_panel") != "arranque" \
            and pieza.get("procedencia"):
        caja.linea(_llano("Procedencia: " + pieza["procedencia"],
                          "la procedencia de una pieza", FORMATO),
                   ancho, 22, color=SUAVE)
    return caja


def _caja_comparacion(fuente: _Fuente, foto: dict) -> _Caja | None:
    comparacion = foto.get("comparacion_foto")
    if not comparacion:
        return None
    caja = _Caja(fuente, 1.0)
    ancho = ANCHO_UTIL - 16
    caja.linea("Comparación contra la foto histórica", ancho, 27,
               True, ACENTO)
    if comparacion.get("declaracion"):
        caja.linea(_llano(comparacion["declaracion"],
                          "la declaración de la comparación", FORMATO),
                   ancho, 24)
    caja.linea("Recorte de hoy: " + _llano(
        " · ".join(comparacion.get("recorte_vivo") or []),
        "el recorte de hoy", FORMATO), ancho, 23, color=SUAVE)
    caja.linea("Recorte de la foto: " + _llano(
        " · ".join(comparacion.get("recorte_foto") or []),
        "el recorte de la foto", FORMATO), ancho, 23, color=SUAVE)
    for fila in comparacion.get("filas") or []:
        hoy = (fila.get("hoy") or {}).get("cifra") or {}
        foto_cifra = (fila.get("foto") or {}).get("cifra") or {}
        diferencia = (fila.get("diferencia") or {}).get("texto")
        texto = (
            f"{fila.get('titulo') or 'Pieza'}: hoy "
            f"{hoy.get('valor_formateado') or 'sin cifra única'} · "
            f"foto histórica "
            f"{foto_cifra.get('valor_formateado') or 'sin cifra única'}"
            f" · {diferencia or fila.get('declaracion') or 'no se resta'}")
        caja.linea(_llano(texto, "una pieza comparada", FORMATO),
                   ancho, 24)
    return caja


# ---------------------------------------------------------------- pie

def _pie_lineas(foto: dict) -> list[tuple[str, bool]]:
    """Pie entero (texto, negrita): procedencia sin truncar."""
    lineas: list[tuple[str, bool]] = [
        ("Procedencia y frescura", True)]
    salidas = foto.get("salidas") or []
    if not salidas:
        lineas.append((
            "Panel manual o de banco: cada pieza declara su "
            "procedencia en su caja.", False))
    for salida in salidas:
        fuentes = salida.get("fuentes") or []
        texto_fuentes = "; ".join(
            f"«{fuente.get('nombre')}»"
            + (" aún sin cargar" if fuente.get("sin_cargar")
               else f" llegó el {fuente.get('llegada_texto')}"
               if fuente.get("llegada_texto") else "")
            + (" (llega tarde)" if fuente.get("tarde") else "")
            for fuente in fuentes)
        texto = f"Salida «{salida.get('salida')}»"
        if texto_fuentes:
            texto += f": {texto_fuentes}"
        if salida.get("ejecutado_texto"):
            texto += f" · ejecutado el {salida['ejecutado_texto']}"
        elif salida.get("estado_codigo") == "sin_ejecutar":
            texto += " · sin ejecutar"
        texto += "."
        lineas.append((_llano(texto, "el pie de la imagen", FORMATO),
                       False))
        if salida.get("frescura"):
            lineas.append((_llano(
                f"Frescura: {salida['frescura']}",
                "la frescura del pie", FORMATO), False))
    for aviso in foto.get("avisos_datos") or []:
        lineas.append((_llano("Aviso de datos: " + aviso,
                              "un aviso de datos", FORMATO), True))
    contexto = foto.get("contexto") or {}
    recorte = " · ".join(contexto.get("recorte_declarado") or [])
    if recorte:
        lineas.append((_llano("Recorte: " + recorte,
                              "el recorte del pie", FORMATO), False))
    personales = foto.get("personales") or {}
    if personales.get("incluidas"):
        texto_personales = ("Personales incluidos porque se pidió "
                            "expresamente: "
                            + ", ".join(personales["incluidas"]) + ".")
    elif personales.get("ocultadas"):
        texto_personales = ("Personales ocultados: "
                            + ", ".join(personales["ocultadas"])
                            + ". Sus valores no viajan en esta imagen.")
    else:
        texto_personales = "Sin columnas personales detectadas."
    lineas.append((_llano(
        f"Exportado el {foto.get('exportada_texto')} "
        f"({foto.get('zona') or 'Europe/Madrid'}). "
        f"{texto_personales} Documento congelado local: no cambia "
        "aunque los datos cambien después y nadie se conecta a "
        "ETLMaster para verlo.", "el pie de la imagen", FORMATO),
        False))
    return lineas


# ------------------------------------------------------------- dibujo

def _rectangulo(lienzo: np.ndarray, x: int, y: int, ancho: int,
                alto: int, fondo, borde) -> None:
    x_fin = min(x + ancho, lienzo.shape[1])
    y_fin = min(y + alto, lienzo.shape[0])
    if fondo:
        lienzo[y:y_fin, x:x_fin] = fondo
    if borde:
        lienzo[y:y + 2, x:x_fin] = borde
        lienzo[y_fin - 2:y_fin, x:x_fin] = borde
        lienzo[y:y_fin, x:x + 2] = borde
        lienzo[y:y_fin, x_fin - 2:x_fin] = borde


def _dibujar_caja(fuente: _Fuente, lienzo: np.ndarray, caja: _Caja,
                  x: float, y_top: float, ancho: float,
                  alto: float) -> None:
    _rectangulo(lienzo, round(x), round(y_top), round(ancho),
                round(alto), caja.fondo, caja.borde)
    y = y_top + 18
    for elemento in caja.elementos:
        if elemento[0] == "linea":
            _clase, texto, tamano, negrita, color, interlineado = elemento
            if texto:
                fuente.dibujar(lienzo, x + 20, y, texto, tamano,
                               negrita, color)
            y += interlineado
        elif elemento[0] == "imagen":
            _clase, imagen, ancho_img, alto_img = elemento
            img_ancho, img_alto, rgb = imagen
            matriz = np.frombuffer(rgb, dtype=np.uint8).reshape(
                img_alto, img_ancho, 3).astype(np.float32)
            escalada = _escalar_bilineal(
                matriz, max(1, round(ancho_img)),
                max(1, round(alto_img - 8)))
            gx = round(x + (ancho - ancho_img) / 2)
            gy = round(y)
            destino = lienzo[gy:gy + escalada.shape[0],
                             gx:gx + escalada.shape[1]]
            destino[:] = np.clip(escalada, 0, 255).astype(np.uint8)
            y += alto_img
        else:
            y += elemento[-1]


def _codificar_png(lienzo: np.ndarray) -> bytes:
    alto, ancho = lienzo.shape[:2]
    # Filtro Sub por fila: comprime mucho mejor el papel y el texto.
    filtrado = lienzo.copy()
    filtrado[:, 1:] = (lienzo[:, 1:].astype(np.int16)
                       - lienzo[:, :-1].astype(np.int16)).astype(np.uint8)
    crudo = np.hstack([
        np.ones((alto, 1), dtype=np.uint8),
        filtrado.reshape(alto, ancho * 3)]).tobytes()
    # El byte de filtro Sub es 1, como el ones de arriba.

    def trozo(clase: bytes, cuerpo: bytes) -> bytes:
        return (struct.pack(">I", len(cuerpo)) + clase + cuerpo
                + struct.pack(">I", zlib.crc32(clase + cuerpo)
                              & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + trozo(b"IHDR", struct.pack(
                ">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + trozo(b"pHYs", struct.pack(">IIB", 5906, 5906, 1))
            + trozo(b"IDAT", zlib.compress(crudo, 6))
            + trozo(b"IEND", b""))


# ------------------------------------------------------------ entrada

def escribir_png_panel(
    foto: dict,
    titulo: str,
    imagenes_png: dict[str, bytes] | None = None,
    imagenes_descartadas: set[str] | None = None,
) -> bytes:
    """PNG documento en claro desde la foto G1, sin recalcular nada.

    Args:
        foto: foto de exportación compuesta en servidor (G1).
        titulo: título del documento elegido en la ventana.
        imagenes_png: PNG del cliente por id de pieza gráfico,
            capturados en claro.
        imagenes_descartadas: piezas cuya imagen se descartó en
            servidor (inválida o columna personal oculta), para
            declararlo en su hueco.

    Returns:
        Bytes del PNG de 1.600 px con pie de procedencia entero.

    Raises:
        ValueError: en llano si el título viene vacío, un texto trae
            un carácter que la fuente del documento no puede
            escribir o el panel supera el tope de altura legible.
    """
    if not isinstance(titulo, str) or not titulo.strip():
        raise ValueError(
            "Pon un título al documento antes de exportar la "
            "imagen PNG: no se ha generado nada.")
    titulo = _llano(titulo.strip(), "el título del documento", FORMATO)
    fuente = _fuente()
    imagenes: dict[str, tuple | None] = {}
    descartadas = set(imagenes_descartadas or set())
    for pieza_id, png in (imagenes_png or {}).items():
        decodificada = decodificar_png(png)
        if decodificada is None:
            descartadas.add(pieza_id)
        else:
            imagenes[pieza_id] = decodificada
    proyecto = (foto.get("proyecto") or {}).get("nombre") or ""
    panel = (foto.get("panel") or {}).get("nombre") or ""
    contexto = foto.get("contexto") or {}
    # Cabecera: líneas preenvueltas (texto, tamaño, negrita, color).
    cabecera: list[tuple[str, float, bool, tuple]] = []
    for parte in _envolver(fuente, titulo, ANCHO_UTIL, 44, True):
        cabecera.append((parte, 44, True, ACENTO))
    # Envueltas como el resto de la cabecera: con los marcadores
    # de personal oculto en proyecto y panel la línea no cabe en
    # el ancho útil y la fecha salía recortada por la derecha
    # (corrección QA final2 0.11.157 P10).
    for parte in _envolver(
            fuente, _llano(
                f"Proyecto «{proyecto}» · Panel «{panel}» · "
                f"Exportado el {foto.get('exportada_texto')}",
                "la cabecera del documento", FORMATO),
            ANCHO_UTIL, 24):
        cabecera.append((parte, 24, False, SUAVE))
    recorte = " · ".join(contexto.get("recorte_declarado") or [])
    if recorte:
        for parte in _envolver(
                fuente, _llano("Recorte puesto: " + recorte,
                               "el recorte declarado", FORMATO),
                ANCHO_UTIL, 25, True):
            cabecera.append((parte, 25, True, TINTA))
    alcance = foto.get("alcance") or {}
    if alcance.get("tipo_panel") != "arranque" \
            and alcance.get("declaracion"):
        for parte in _envolver(
                fuente, _llano(alcance["declaracion"],
                               "la declaración de alcance", FORMATO),
                ANCHO_UTIL, 23):
            cabecera.append((parte, 23, False, SUAVE))
    for aviso in foto.get("avisos_datos") or []:
        for parte in _envolver(
                fuente, _llano("Aviso de datos: " + aviso,
                               "un aviso de datos", FORMATO),
                ANCHO_UTIL, 25, True):
            cabecera.append((parte, 25, True, NIVELES["ambar"]))
    personales = foto.get("personales") or {}
    if personales.get("incluidas"):
        texto = ("Columnas personales incluidas porque se pidió "
                 "expresamente: "
                 + ", ".join(personales["incluidas"]) + ".")
        color, negrita = NIVELES["rojo"], True
    elif personales.get("ocultadas"):
        texto = ("Columnas personales ocultadas: "
                 + ", ".join(personales["ocultadas"])
                 + ". Sus valores no viajan en esta imagen.")
        color, negrita = SUAVE, False
    else:
        texto = ""
        color, negrita = SUAVE, False
    if texto:
        for parte in _envolver(
                fuente, _llano(texto, "la declaración de personales",
                               FORMATO), ANCHO_UTIL, 23, negrita):
            cabecera.append((parte, 23, negrita, color))
    alto_cabecera = sum(tamano + 10 for _t, tamano, _n, _c in cabecera)
    # Piezas en su orden visual (posición) y tamaño relativo.
    piezas = list(enumerate(foto.get("piezas") or []))
    piezas.sort(key=lambda par: (
        (par[1].get("posicion") or {}).get("y") or 0,
        (par[1].get("posicion") or {}).get("x") or 0, par[0]))
    filas: list[list[_Caja]] = []
    fila_actual: list[_Caja] = []
    y_actual = None
    ancho_actual = 0.0
    for _indice, pieza in piezas:
        posicion = pieza.get("posicion") or {}
        fraccion = min(max((posicion.get("ancho") or 4) / 12,
                           2 / 12), 1.0)
        ancho_caja = fraccion * ANCHO_UTIL - 16
        caja = _caja_pieza(fuente, foto, pieza, ancho_caja, imagenes,
                           descartadas)
        misma_fila = y_actual is not None \
            and (posicion.get("y") or 0) == y_actual \
            and ancho_actual + fraccion <= 1.001
        if fila_actual and not misma_fila:
            filas.append(fila_actual)
            fila_actual = []
            ancho_actual = 0.0
        fila_actual.append(caja)
        ancho_actual += fraccion
        y_actual = posicion.get("y") or 0
    if fila_actual:
        filas.append(fila_actual)
    caja_comparacion = _caja_comparacion(fuente, foto)
    if caja_comparacion is not None:
        filas.append([caja_comparacion])
    pie: list[tuple[str, bool]] = []
    for texto, negrita in _pie_lineas(foto):
        for parte in _envolver(fuente, texto, ANCHO_UTIL, 23, negrita):
            pie.append((parte, negrita))
    alto_pie = 28 + sum(23 + 9 for _t, _n in pie)
    alto_total = round(
        MARGEN + alto_cabecera + 24
        + sum(max(caja.alto for caja in fila) + 20 for fila in filas)
        + 16 + alto_pie + MARGEN)
    if alto_total > ALTO_MAXIMO:
        raise ValueError(
            "Este panel es demasiado largo para una sola imagen "
            "legible (saldría una imagen altísima que en un correo "
            "no se podría leer): no se ha generado nada recortado. "
            "Exporta el PDF A4 apaisado con anexo, que pagina el "
            "panel entero, o reduce las piezas del panel.")
    lienzo = np.empty((alto_total, ANCHO, 3), dtype=np.uint8)
    lienzo[:] = PAPEL
    y = float(MARGEN)
    for texto, tamano, negrita, color in cabecera:
        if texto:
            fuente.dibujar(lienzo, MARGEN, y, texto, tamano, negrita,
                           color)
        y += tamano + 10
    y += 24
    for fila in filas:
        alto_fila = max(caja.alto for caja in fila)
        x = float(MARGEN)
        for caja in fila:
            ancho_caja = caja.fraccion * ANCHO_UTIL - 16
            _dibujar_caja(fuente, lienzo, caja, x, y, ancho_caja,
                          alto_fila)
            x += caja.fraccion * ANCHO_UTIL
        y += alto_fila + 20
    y += 16
    lienzo[round(y):round(y) + 3, MARGEN:ANCHO - MARGEN] = ACENTO
    y += 28
    for texto, negrita in pie:
        if texto:
            fuente.dibujar(lienzo, MARGEN, y, texto, 23, negrita,
                           ACENTO if texto == "Procedencia y frescura"
                           else SUAVE)
        y += 23 + 9
    return _codificar_png(lienzo)
