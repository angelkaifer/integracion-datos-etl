"""PDF A4 apaisado + anexo del panel (F5 Grupo 2, D3/D4 A).

Escritor puro: viste la foto de exportación G1 tal cual, sin
recalcular ninguna cifra ni redeclara recorte o frescura por otro
camino. Los gráficos llegan como imagen PNG del cliente (ECharts
tal como se ve en pantalla, D4 A) y solo se incrustan; título,
resumen, leyenda y cifras exactas los escribe este módulo desde la
foto. Sin imagen válida la pieza entra con su tabla exacta y la
declaración de que va sin imagen: nunca hueco mudo.

Sin dependencias: PDF 1.4 con fuentes base WinAnsi, como
``escribir_pdf`` de la copia de informe (que no se toca). Los
símbolos conocidos de la foto que WinAnsi no tiene (✓, ⚠…) se
traducen a texto llano declarado; cualquier otro carácter que no
cabe rechaza en llano nombrando dónde está, nunca sale «?».
El PNG se decodifica con la stdlib (lo que ECharts entrega:
RGB/RGBA 8 bits sin entrelazar) y se incrusta con FlateDecode.
"""
import struct
import zlib
from typing import Any

import numpy as np

ANCHO_PAGINA = 841.89   # A4 apaisado
ALTO_PAGINA = 595.28
MARGEN = 36.0
ANCHO_UTIL = ANCHO_PAGINA - 2 * MARGEN
PIE_ALTO = 64.0         # zona reservada al pie en cada página
TOPE_CONTENIDO = ALTO_PAGINA - MARGEN
SUELO_CONTENIDO = PIE_ALTO + 6

TINTA = (0.11, 0.16, 0.19)
SUAVE = (0.33, 0.42, 0.45)
ACENTO = (0.05, 0.49, 0.53)
BORDE = (0.81, 0.85, 0.86)
FONDO_CAJA = (0.98, 0.98, 0.97)
FONDO_AVISO = (1.0, 0.95, 0.84)
BORDE_AVISO = (0.88, 0.66, 0.12)
NIVELES = {
    "verde": (0.11, 0.48, 0.24),
    "ambar": (0.62, 0.42, 0.05),
    "rojo": (0.70, 0.15, 0.12),
}

# Símbolos de pantalla que la fuente base no puede escribir: se
# dicen en llano en el documento, no se pierden en silencio. Lo que
# genera la propia app (el menos tipográfico de la alerta «Caída
# fuerte: −98 %», los iconos de estado ✕/○/■ de la procedencia)
# nunca puede bloquear la exportación ni pedir al usuario que
# cambie un carácter que no tecleó (QA entera 3 F5, 0.11.161).
_SIMBOLOS_LLANOS = {
    "−": "-",
    "✓": "Correcto:",
    "⚠": "Aviso:",
    "✕": "Error:",
    "⛔": "Rojo:",
    "▲": "sube",
    "▼": "baja",
    "↑": "sube",
    "↓": "baja",
    "●": "-",
    "○": "",
    "■": "",
    "◐": "",
    "▶": "",
    "✦": "",
    "ⓘ": "",
    "→": "->",
    "←": "<-",
    "↔": "<->",
    "≤": "<=",
    "≥": ">=",
    "≠": "distinto de",
    "×": "x",
}


def _llano(texto: Any, donde: str, formato: str = "PDF") -> str:
    """Texto listo para WinAnsi o rechazo en llano nombrando dónde.

    Traduce los símbolos conocidos; si queda un carácter que la
    fuente del PDF no puede escribir, rechaza sin generar un
    documento cambiado en silencio (matriz G2 punto 15).
    """
    salida = str(texto if texto is not None else "")
    for simbolo, palabra in _SIMBOLOS_LLANOS.items():
        salida = salida.replace(simbolo, palabra)
    salida = " ".join(salida.split()) if "\n" not in salida else salida
    for caracter in salida:
        if ord(caracter) < 0x20 and caracter not in "\n\t":
            raise ValueError(
                f"En {donde} hay un carácter de control que el "
                f"{formato} no puede guardar: no se genera un documento "
                "cambiado. Quítalo de ese texto y vuelve a "
                "intentarlo.")
        try:
            caracter.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(
                f"En {donde} hay un carácter («{caracter}») que la "
                f"fuente del {formato} no puede escribir y saldría como "
                "«?»: no se genera un documento cambiado. Cambia "
                "ese carácter en la pieza y vuelve a intentarlo."
            ) from None
    return salida


def _escapar(texto: str) -> bytes:
    return (texto.replace("\\", "\\\\").replace("(", "\\(")
            .replace(")", "\\)").encode("cp1252"))


def _envolver(texto: str, ancho: float, tamano: float,
              negrita: bool = False) -> list[str]:
    """Parte un texto en líneas que caben en ``ancho`` puntos.

    Estimación Helvetica: ~0,50 del tamaño por carácter (0,53 en
    negrita). Palabra más larga que la línea se parte por
    caracteres: ningún texto se trunca en silencio.
    """
    factor = 0.53 if negrita else 0.50
    maximo = max(4, int(ancho / (tamano * factor)))
    lineas: list[str] = []
    for parrafo in str(texto).split("\n"):
        palabras = parrafo.split()
        if not palabras:
            lineas.append("")
            continue
        actual = ""
        for palabra in palabras:
            while len(palabra) > maximo:
                if actual:
                    lineas.append(actual)
                    actual = ""
                lineas.append(palabra[:maximo])
                palabra = palabra[maximo:]
            if not actual:
                actual = palabra
            elif len(actual) + 1 + len(palabra) <= maximo:
                actual += " " + palabra
            else:
                lineas.append(actual)
                actual = palabra
        if actual:
            lineas.append(actual)
    return lineas or [""]


def _numero(valor: Any, decimales: int = 0) -> str:
    """Número español (miles con punto, decimal con coma)."""
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        return str(valor if valor is not None else "")
    texto = f"{float(valor):,.{decimales}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _valor_celda(valor: Any, tipo: str = "") -> str:
    if valor is None or valor == "":
        return ""
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, int):
        return _numero(valor)
    if isinstance(valor, float):
        decimales = 2 if tipo in ("numero", "moneda") else (
            0 if float(valor).is_integer() else 2)
        return _numero(valor, decimales)
    return str(valor)


# ---------------------------------------------------------------- PNG

def decodificar_png(datos: bytes) -> tuple[int, int, bytes] | None:
    """PNG -> (ancho, alto, RGB crudo) sin librería de imagen, o None.

    Solo lo que ECharts entrega por ``getDataURL``: 8 bits (o 16,
    se toma el byte alto), gris/RGB/paleta/alfa, sin entrelazar.
    Lo que no encaje devuelve None y la pieza va sin imagen
    declarada, nunca rompe el documento.
    """
    try:
        if not isinstance(datos, bytes) or datos[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        pos = 8
        ancho = alto = profundidad = tipo_color = entrelazado = None
        paleta: list[tuple[int, int, int]] = []
        idat = bytearray()
        while pos + 8 <= len(datos):
            largo = struct.unpack(">I", datos[pos:pos + 4])[0]
            clase = datos[pos + 4:pos + 8]
            cuerpo = datos[pos + 8:pos + 8 + largo]
            if len(cuerpo) != largo:
                return None
            pos += 12 + largo
            if clase == b"IHDR":
                (ancho, alto, profundidad, tipo_color,
                 _comp, _filtro, entrelazado) = struct.unpack(
                    ">IIBBBBB", cuerpo[:13])
            elif clase == b"PLTE":
                paleta = [(cuerpo[i], cuerpo[i + 1], cuerpo[i + 2])
                          for i in range(0, len(cuerpo) - 2, 3)]
            elif clase == b"IDAT":
                idat += cuerpo
            elif clase == b"IEND":
                break
        if not ancho or not alto or entrelazado != 0 \
                or profundidad not in (8, 16) \
                or tipo_color not in (0, 2, 3, 4, 6) \
                or ancho > 2400 or alto > 1800:
            return None
        canales = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[tipo_color]
        bytes_muestra = profundidad // 8
        paso = canales * bytes_muestra
        crudo = zlib.decompress(bytes(idat))
        esperado = alto * (1 + ancho * paso)
        if len(crudo) < esperado:
            return None
        # Desfiltrado PNG por fila. None/Sub/Up van vectorizados
        # con numpy (ya dependencia base): el PNG de canvas de
        # Chrome usa Up en todas las filas y el bucle por byte
        # tardaba segundos por gráfico a tamaño de documento
        # (G3). Average/Paeth, con dependencia del píxel anterior,
        # siguen por byte como en G2.
        matriz = np.frombuffer(
            crudo[:esperado], dtype=np.uint8).reshape(
                alto, 1 + ancho * paso)
        filtros = matriz[:, 0]
        if int(filtros.max()) > 4:
            return None
        datos_filas = matriz[:, 1:]
        filas = np.empty((alto, ancho * paso), dtype=np.uint8)
        anterior = np.zeros(ancho * paso, dtype=np.uint8)
        for indice in range(alto):
            filtro = int(filtros[indice])
            fila_cruda = datos_filas[indice]
            if filtro == 0:
                fila = fila_cruda.copy()
            elif filtro == 1:
                fila = np.cumsum(
                    fila_cruda.reshape(ancho, paso),
                    axis=0, dtype=np.uint8).reshape(-1)
            elif filtro == 2:
                fila = fila_cruda + anterior
            else:
                fila_b = bytearray(fila_cruda.tobytes())
                anterior_b = anterior.tobytes()
                for i in range(len(fila_b)):
                    izquierda = fila_b[i - paso] if i >= paso else 0
                    arriba = anterior_b[i]
                    arriba_izq = anterior_b[i - paso] \
                        if i >= paso else 0
                    if filtro == 3:
                        fila_b[i] = (fila_b[i]
                                     + (izquierda + arriba) // 2) & 0xFF
                    else:
                        p = izquierda + arriba - arriba_izq
                        pa = abs(p - izquierda)
                        pb = abs(p - arriba)
                        pc = abs(p - arriba_izq)
                        predictor = (izquierda
                                     if pa <= pb and pa <= pc
                                     else arriba if pb <= pc
                                     else arriba_izq)
                        fila_b[i] = (fila_b[i] + predictor) & 0xFF
                fila = np.frombuffer(
                    bytes(fila_b), dtype=np.uint8).copy()
            filas[indice] = fila
            anterior = fila
        # A RGB componiendo el alfa sobre blanco (papel).
        pixeles = filas.reshape(alto, ancho, paso)
        muestras = pixeles[:, :, [c * bytes_muestra
                                  for c in range(canales)]]
        if tipo_color == 0:
            rgb = np.repeat(muestras, 3, axis=2)
        elif tipo_color == 2:
            rgb = muestras
        elif tipo_color == 3:
            if not paleta or int(muestras.max()) >= len(paleta):
                return None
            rgb = np.array(paleta, dtype=np.uint8)[
                muestras[:, :, 0]]
        elif tipo_color == 4:
            gris = muestras[:, :, 0].astype(np.uint16)
            alfa = muestras[:, :, 1].astype(np.uint16)
            compuesto = ((gris * alfa + 255 * (255 - alfa)) // 255
                         ).astype(np.uint8)
            rgb = np.repeat(compuesto[:, :, None], 3, axis=2)
        else:
            base = muestras[:, :, :3].astype(np.uint16)
            alfa = muestras[:, :, 3:].astype(np.uint16)
            rgb = ((base * alfa + 255 * (255 - alfa)) // 255
                   ).astype(np.uint8)
        return ancho, alto, np.ascontiguousarray(rgb).tobytes()
    except (zlib.error, struct.error, IndexError, OverflowError):
        return None


# ------------------------------------------------------------ lienzo

class _Documento:
    """Páginas apaisadas con pie común y objetos imagen."""

    def __init__(self, pie_lineas: list[str]):
        self.paginas: list[list[bytes]] = []
        self.secciones: list[str] = []
        self.imagenes: list[tuple[int, int, bytes]] = []
        self.pie_lineas = pie_lineas
        self.ops: list[bytes] = []
        self.y = TOPE_CONTENIDO
        self.seccion = "Resumen"

    def nueva_pagina(self, seccion: str | None = None) -> None:
        if self.ops:
            self.paginas.append(self.ops)
            self.secciones.append(self.seccion)
        if seccion:
            self.seccion = seccion
        self.ops = []
        self.y = TOPE_CONTENIDO

    def registrar_imagen(self, imagen: tuple[int, int, bytes]) -> str:
        self.imagenes.append(imagen)
        return f"Im{len(self.imagenes)}"

    def texto(self, x: float, y: float, texto: str, tamano: float = 9,
              negrita: bool = False, color=TINTA) -> None:
        fuente = "F2" if negrita else "F1"
        self.ops.append(
            f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg "
            f"BT /{fuente} {tamano:.1f} Tf {x:.1f} {y:.1f} Td ("
            .encode() + _escapar(texto) + b") Tj ET")

    def rectangulo(self, x: float, y_top: float, ancho: float,
                   alto: float, fondo=None, borde=BORDE,
                   grosor: float = 0.7) -> None:
        y = y_top - alto
        if fondo:
            self.ops.append(
                f"{fondo[0]:.3f} {fondo[1]:.3f} {fondo[2]:.3f} rg "
                f"{x:.1f} {y:.1f} {ancho:.1f} {alto:.1f} re f".encode())
        if borde:
            self.ops.append(
                f"{borde[0]:.3f} {borde[1]:.3f} {borde[2]:.3f} RG "
                f"{grosor:.1f} w {x:.1f} {y:.1f} {ancho:.1f} "
                f"{alto:.1f} re S".encode())

    def linea(self, x1: float, x2: float, y: float, color=BORDE,
              grosor: float = 0.6) -> None:
        self.ops.append(
            f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} RG "
            f"{grosor:.1f} w {x1:.1f} {y:.1f} m {x2:.1f} {y:.1f} l S"
            .encode())

    def imagen_en(self, nombre: str, x: float, y_top: float,
                  ancho: float, alto: float) -> None:
        self.ops.append(
            f"q {ancho:.1f} 0 0 {alto:.1f} {x:.1f} "
            f"{y_top - alto:.1f} cm /{nombre} Do Q".encode())

    def parrafo(self, texto: str, tamano: float = 9,
                negrita: bool = False, color=TINTA,
                x: float = MARGEN, ancho: float = ANCHO_UTIL,
                sangria: float = 0) -> None:
        """Párrafo que fluye paginando si hace falta."""
        interlineado = tamano + 3
        for linea in _envolver(texto, ancho - sangria, tamano, negrita):
            if self.y - interlineado < SUELO_CONTENIDO:
                self.nueva_pagina()
            self.y -= interlineado
            if linea:
                self.texto(x + sangria, self.y + 2, linea, tamano,
                           negrita, color)

    def titulo_seccion(self, texto: str) -> None:
        if self.y - 34 < SUELO_CONTENIDO:
            self.nueva_pagina()
        self.y -= 8
        self.parrafo(texto, 13, True, ACENTO)
        self.linea(MARGEN, MARGEN + ANCHO_UTIL, self.y - 2, ACENTO, 1.0)
        self.y -= 8

    def tabla(self, columnas: list[str], filas: list[list[str]],
              tamano: float = 8.5) -> None:
        """Tabla paginada con cabecera repetida, celdas enteras."""
        if not columnas:
            self.parrafo("Sin columnas que enseñar.", tamano, color=SUAVE)
            return
        pesos = []
        for indice, nombre in enumerate(columnas):
            mayor = max([len(nombre)] + [len(fila[indice])
                                         for fila in filas] or [6])
            pesos.append(min(max(mayor, 6), 40))
        suma = sum(pesos)
        anchos = [ANCHO_UTIL * peso / suma for peso in pesos]
        interlineado = tamano + 3.5

        def cabecera() -> None:
            celdas = [_envolver(nombre, anchos[i] - 6, tamano, True)
                      for i, nombre in enumerate(columnas)]
            for numero in range(max(len(c) for c in celdas)):
                if self.y - interlineado < SUELO_CONTENIDO:
                    self.nueva_pagina()
                self.y -= interlineado
                x = MARGEN
                for indice, celda in enumerate(celdas):
                    if numero < len(celda):
                        self.texto(x + 3, self.y + 2, celda[numero],
                                   tamano, True, ACENTO)
                    x += anchos[indice]
            self.y -= 2
            self.linea(MARGEN, MARGEN + ANCHO_UTIL, self.y, ACENTO, 0.9)
            self.y -= 3

        cabecera()
        if not filas:
            self.parrafo("Sin filas en la muestra.", tamano, color=SUAVE)
            return
        for fila in filas:
            celdas = [_envolver(valor, anchos[i] - 6, tamano)
                      for i, valor in enumerate(fila)]
            lineas_fila = max(len(c) for c in celdas)
            if lineas_fila * interlineado <= \
                    TOPE_CONTENIDO - SUELO_CONTENIDO - 30 \
                    and self.y - lineas_fila * interlineado \
                    < SUELO_CONTENIDO:
                self.nueva_pagina()
                cabecera()
            for numero in range(lineas_fila):
                if self.y - interlineado < SUELO_CONTENIDO:
                    self.nueva_pagina()
                    cabecera()
                self.y -= interlineado
                x = MARGEN
                for indice, celda in enumerate(celdas):
                    if numero < len(celda) and celda[numero]:
                        self.texto(x + 3, self.y + 2, celda[numero],
                                   tamano)
                    x += anchos[indice]
            self.y -= 1.5
            self.linea(MARGEN, MARGEN + ANCHO_UTIL, self.y, BORDE, 0.3)
            self.y -= 1.5

    def cerrar(self) -> bytes:
        if self.ops or not self.paginas:
            self.paginas.append(self.ops)
            self.secciones.append(self.seccion)
            self.ops = []
        total = len(self.paginas)
        # Pie en cada página, con el total ya conocido.
        for indice, ops in enumerate(self.paginas):
            pie: list[bytes] = []
            y = PIE_ALTO - 4
            # Se dibuja con un lienzo temporal para reutilizar texto().
            temporal = _Documento.__new__(_Documento)
            temporal.ops = pie
            temporal.linea(MARGEN, MARGEN + ANCHO_UTIL, y + 10,
                           ACENTO, 0.8)
            for linea in self.pie_lineas:
                y -= 9.5
                temporal.texto(MARGEN, y, linea, 7.5, color=SUAVE)
            etiqueta = (f"{self.secciones[indice]} · Página "
                        f"{indice + 1} de {total}")
            temporal.texto(
                ANCHO_PAGINA - MARGEN - len(etiqueta) * 3.9,
                PIE_ALTO - 13.5, etiqueta, 7.5, True, SUAVE)
            ops.extend(pie)
        # Objetos: catálogo, páginas, fuentes, imágenes, páginas.
        objetos: list[bytes] = []
        base_imagen = 5
        ids_imagen = [base_imagen + i for i in range(len(self.imagenes))]
        base_pagina = base_imagen + len(self.imagenes)
        ids_pagina = [base_pagina + 2 * i for i in range(total)]
        objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        hijos = " ".join(f"{i} 0 R" for i in ids_pagina)
        objetos.append(f"<< /Type /Pages /Kids [{hijos}] /Count "
                       f"{total} >>".encode())
        objetos.append(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
            b"/Encoding /WinAnsiEncoding >>")
        objetos.append(
            b"<< /Type /Font /Subtype /Type1 /BaseFont "
            b"/Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        for ancho, alto, rgb in self.imagenes:
            flujo = zlib.compress(rgb, 6)
            objetos.append(
                f"<< /Type /XObject /Subtype /Image /Width {ancho} "
                f"/Height {alto} /ColorSpace /DeviceRGB "
                f"/BitsPerComponent 8 /Filter /FlateDecode "
                f"/Length {len(flujo)} >>\nstream\n".encode()
                + flujo + b"\nendstream")
        recursos_img = ""
        if ids_imagen:
            recursos_img = " /XObject << " + " ".join(
                f"/Im{i + 1} {id_img} 0 R"
                for i, id_img in enumerate(ids_imagen)) + " >>"
        for indice, ops in enumerate(self.paginas):
            flujo = b"\n".join(ops)
            objetos.append(
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 "
                f"{ANCHO_PAGINA:.2f} {ALTO_PAGINA:.2f}] /Resources "
                f"<< /Font << /F1 3 0 R /F2 4 0 R >>{recursos_img} >> "
                f"/Contents {ids_pagina[indice] + 1} 0 R >>".encode())
            objetos.append(
                b"<< /Length " + str(len(flujo)).encode()
                + b" >>\nstream\n" + flujo + b"\nendstream")
        salida = bytearray(b"%PDF-1.4\n")
        desplazamientos = []
        for numero, objeto in enumerate(objetos, start=1):
            desplazamientos.append(len(salida))
            salida += f"{numero} 0 obj\n".encode() + objeto + b"\nendobj\n"
        inicio = len(salida)
        salida += f"xref\n0 {len(objetos) + 1}\n".encode()
        salida += b"0000000000 65535 f \n"
        for desplazamiento in desplazamientos:
            salida += f"{desplazamiento:010d} 00000 n \n".encode()
        salida += (f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R "
                   f">>\nstartxref\n{inicio}\n%%EOF\n").encode()
        return bytes(salida)


# ------------------------------------------------------------- piezas

def _titulo_pieza(pieza: dict, formato: str = "PDF") -> str:
    datos = pieza.get("datos") or {}
    extras = datos.get("extras") or {}
    return _llano(extras.get("titulo_visible") or pieza.get("titulo")
                  or "Pieza", "el título de una pieza", formato)


def _leyenda_grafico(pieza: dict, formato: str = "PDF") -> list[str]:
    """Leyenda textual con valores exactos de la foto, no del píxel."""
    datos = pieza.get("datos") or {}
    tabla = datos.get("tabla_exacta") or {}
    filas = tabla.get("filas") or []
    columnas = [c.get("nombre") for c in tabla.get("columnas") or []]
    lineas = []
    if filas and len(columnas) >= 2:
        for fila in filas:
            partes = []
            for nombre in columnas:
                valor = fila.get(nombre)
                partes.append(_llano(
                    _valor_celda(valor), "la leyenda de un gráfico",
                    formato))
            lineas.append(": ".join(p for p in partes if p != ""))
        return lineas
    for punto in datos.get("puntos") or []:
        if isinstance(punto, dict):
            etiqueta = punto.get("x")
            valor = punto.get("y")
            serie = punto.get("serie")
            texto = f"{etiqueta}: {_valor_celda(valor)}"
            if serie:
                texto += f" ({serie})"
            lineas.append(_llano(texto, "la leyenda de un gráfico", formato))
    return lineas


class _Caja:
    """Caja del resumen: elementos preenvueltos a su ancho."""

    def __init__(self, fraccion: float):
        self.fraccion = fraccion
        self.elementos: list[tuple] = []
        self.fondo = FONDO_CAJA
        self.borde = BORDE

    @property
    def alto(self) -> float:
        return 14 + sum(elemento[-1] for elemento in self.elementos)

    def linea(self, texto: str, ancho: float, tamano: float = 9,
              negrita: bool = False, color=TINTA) -> None:
        for parte in _envolver(texto, ancho - 16, tamano, negrita):
            self.elementos.append(
                ("linea", parte, tamano, negrita, color, tamano + 3))

    def espacio(self, alto: float) -> None:
        self.elementos.append(("espacio", alto))

    def imagen(self, nombre: str, ancho: float, alto: float) -> None:
        self.elementos.append(("imagen", nombre, ancho, alto + 4))


def _caja_pieza(doc: _Documento, foto: dict, pieza: dict,
                ancho: float, imagenes: dict[str, tuple | None],
                descartadas: set[str]) -> _Caja:
    posicion = pieza.get("posicion") or {}
    fraccion = min(max((posicion.get("ancho") or 4) / 12, 2 / 12), 1.0)
    caja = _Caja(fraccion)
    datos = pieza.get("datos") or {}
    tipo = pieza.get("tipo")
    caja.linea(_titulo_pieza(pieza), ancho, 10, True, ACENTO)
    if pieza.get("aviso_en_su_hueco"):
        caja.fondo = FONDO_AVISO
        caja.borde = BORDE_AVISO
        caja.linea("Aviso: " + _llano(pieza["aviso_en_su_hueco"],
                                      "el aviso de una pieza"),
                   ancho, 9, True)
        return caja
    if tipo == "indicador" or datos.get("valor") is not None:
        cifra = pieza.get("cifra") or {}
        valor = cifra.get("valor_formateado") or datos.get(
            "valor_formateado")
        if valor is None and datos.get("valor") is not None:
            valor = _numero(datos["valor"], datos.get("decimales") or 0)
        caja.linea(_llano(valor if valor is not None else "Sin cifra",
                          "la cifra de un indicador"), ancho, 19, True)
        etiqueta = cifra.get("etiqueta") or datos.get("etiqueta")
        if etiqueta:
            caja.linea(_llano(etiqueta, "la etiqueta de un indicador"),
                       ancho, 8.5, color=SUAVE)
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
            caja.linea(_llano(texto.strip(),
                              "la comparación de un indicador"),
                       ancho, 8.5, color=SUAVE)
        semaforo = datos.get("semaforo")
        if semaforo:
            nivel = str(semaforo.get("nivel") or "")
            palabra = {"verde": "Verde", "ambar": "Ámbar",
                       "rojo": "Rojo"}.get(nivel, nivel)
            caja.linea(_llano(f"Semáforo: {palabra}",
                              "el semáforo de un indicador"),
                       ancho, 8.5, True, NIVELES.get(nivel, TINTA))
        if datos.get("resumen"):
            caja.linea(_llano(datos["resumen"],
                              "el resumen de un indicador"),
                       ancho, 8.5, color=SUAVE)
    elif tipo == "grafico" or datos.get("puntos") is not None:
        imagen = imagenes.get(pieza["id"])
        if imagen:
            img_ancho, img_alto, _rgb = imagen
            ancho_img = ancho - 16
            alto_img = min(98.0, ancho_img * img_alto / max(img_ancho, 1))
            ancho_img = alto_img * img_ancho / max(img_alto, 1) \
                if alto_img >= 98.0 else ancho_img
            nombre = doc.registrar_imagen(imagen)
            caja.imagen(nombre, ancho_img, alto_img)
        resumen = (datos.get("extras") or {}).get("resumen_corto") \
            or datos.get("resumen")
        if resumen:
            caja.linea(_llano(resumen, "el resumen de un gráfico"),
                       ancho, 8.5, color=SUAVE)
        leyenda = _leyenda_grafico(pieza)
        if leyenda:
            caja.linea("Leyenda con valores: " + " · ".join(leyenda),
                       ancho, 8.5)
        if not imagen:
            if pieza["id"] in descartadas:
                caja.linea(
                    "La imagen de este gráfico no se ha podido "
                    "incrustar (no era una imagen válida o la pieza "
                    "agrupa una columna personal oculta o en pantalla "
                    "enseña el reparto completo sin el cruce "
                    "puesto); van sus cifras exactas en la leyenda y en el anexo.",
                    ancho, 8.5, color=SUAVE)
            else:
                caja.linea(
                    "Sin imagen de este gráfico en el documento; "
                    "van sus cifras exactas en la leyenda y en el "
                    "anexo.", ancho, 8.5, color=SUAVE)
    elif tipo == "alerta" or datos.get("mensaje"):
        nivel = str(datos.get("nivel") or "ambar")
        palabra = {"verde": "Verde", "ambar": "Ámbar",
                   "rojo": "Rojo"}.get(nivel, nivel)
        caja.fondo = FONDO_AVISO if nivel != "verde" else FONDO_CAJA
        caja.borde = NIVELES.get(nivel, BORDE_AVISO)
        caja.linea(_llano(f"{palabra} · {datos.get('mensaje') or ''}",
                          "el mensaje de una alerta"),
                   ancho, 10, True, NIVELES.get(nivel, TINTA))
        if datos.get("detalle"):
            caja.linea(_llano(datos["detalle"],
                              "el detalle de una alerta"), ancho, 9)
        if datos.get("valor") is not None:
            texto = f"Valor: {_valor_celda(datos['valor'])}"
            if datos.get("umbral") is not None:
                texto += f" · Umbral: {_valor_celda(datos['umbral'])}"
            caja.linea(texto, ancho, 8.5, color=SUAVE)
    elif tipo == "texto" or datos.get("texto"):
        caja.linea(_llano(datos.get("texto") or "",
                          "el texto de una pieza"), ancho, 9.5)
    elif tipo == "tabla" or datos.get("filas") is not None:
        if datos.get("resumen"):
            caja.linea(_llano(datos["resumen"],
                              "el resumen de una tabla"),
                       ancho, 8.5, color=SUAVE)
        detalle = foto.get("detalle") or {}
        if detalle.get("pieza_id") == pieza["id"] \
                and detalle.get("declaracion"):
            caja.linea(_llano(detalle["declaracion"],
                              "la declaración del detalle"), ancho, 8.5)
            caja.linea("Las filas de la muestra van en el anexo.",
                       ancho, 8.5, color=SUAVE)
        else:
            columnas = [c.get("nombre") for c in
                        datos.get("columnas") or []]
            filas = datos.get("filas") or []
            for fila in filas[:6]:
                if isinstance(fila, dict):
                    texto = " · ".join(
                        f"{nombre}: {_valor_celda(fila.get(nombre))}"
                        for nombre in columnas)
                    caja.linea(_llano(texto, "una fila de tabla"),
                               ancho, 8.5)
            if len(filas) > 6:
                caja.linea(
                    f"Y {_numero(len(filas) - 6)} filas más en el "
                    "anexo, con la tabla entera de la foto.",
                    ancho, 8.5, color=SUAVE)
            if not filas:
                caja.linea("Sin filas que enseñar.", ancho, 8.5,
                           color=SUAVE)
    elif tipo == "filtro":
        caja.linea(_llano(datos.get("texto") or datos.get("resumen")
                          or "Filtro puesto en la vista.",
                          "un filtro del panel"), ancho, 9)
    else:
        texto = datos.get("resumen") or datos.get("texto") or \
            "Pieza sin cifra única que congelar; su procedencia va " \
            "en el anexo."
        caja.linea(_llano(texto, "el resumen de una pieza"), ancho, 9)
    if pieza.get("declaracion"):
        caja.linea(_llano(pieza["declaracion"],
                          "la declaración de una pieza"),
                   ancho, 8, color=SUAVE)
    return caja


def _dibujar_caja(doc: _Documento, caja: _Caja, x: float,
                  y_top: float, ancho: float, alto: float) -> None:
    doc.rectangulo(x, y_top, ancho, alto, caja.fondo, caja.borde)
    y = y_top - 7
    for elemento in caja.elementos:
        if elemento[0] == "linea":
            _clase, texto, tamano, negrita, color, interlineado = elemento
            y -= interlineado
            if texto:
                doc.texto(x + 8, y + 2, texto, tamano, negrita, color)
        elif elemento[0] == "imagen":
            _clase, nombre, ancho_img, alto_img = elemento
            doc.imagen_en(nombre, x + (ancho - ancho_img) / 2, y,
                          ancho_img, alto_img - 4)
            y -= alto_img
        else:
            y -= elemento[-1]


def _dibujar_caja_larga(doc: _Documento, caja: _Caja, x: float,
                        ancho: float, cabecera: str) -> None:
    """Caja más alta que una página: fluye sin truncar nada."""
    y_top = doc.y
    y = y_top - 7
    doc.rectangulo(x, y_top, ancho, y_top - SUELO_CONTENIDO,
                   caja.fondo, caja.borde)
    for elemento in caja.elementos:
        alto_elemento = elemento[-1]
        if y - alto_elemento < SUELO_CONTENIDO + 4:
            doc.nueva_pagina()
            doc.parrafo(cabecera, 10, True, ACENTO)
            doc.y -= 4
            y_top = doc.y
            y = y_top - 7
            doc.rectangulo(x, y_top, ancho, y_top - SUELO_CONTENIDO,
                           caja.fondo, caja.borde)
        if elemento[0] == "linea":
            _clase, texto, tamano, negrita, color, interlineado = elemento
            y -= interlineado
            if texto:
                doc.texto(x + 8, y + 2, texto, tamano, negrita, color)
        elif elemento[0] == "imagen":
            _clase, nombre, ancho_img, alto_img = elemento
            doc.imagen_en(nombre, x + (ancho - ancho_img) / 2, y,
                          ancho_img, alto_img - 4)
            y -= alto_img
        else:
            y -= alto_elemento
    doc.y = y - 7


# ---------------------------------------------------------------- pie

def _pie_lineas(foto: dict) -> list[str]:
    contexto = foto.get("contexto") or {}
    recorte = " · ".join(contexto.get("recorte_declarado") or [])
    personales = foto.get("personales") or {}
    if personales.get("incluidas"):
        texto_personales = ("Personales incluidos porque se pidió "
                            "expresamente: "
                            + ", ".join(personales["incluidas"]) + ".")
    elif personales.get("ocultadas"):
        texto_personales = ("Personales ocultados: "
                            + ", ".join(personales["ocultadas"]) + ".")
    else:
        texto_personales = "Sin columnas personales detectadas."
    procedencias = []
    for salida in foto.get("salidas") or []:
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
        procedencias.append(texto)
    linea1 = "Procedencia y frescura: " + (
        " | ".join(procedencias) if procedencias else
        "panel manual o de banco; procedencia por pieza en el anexo.")
    if foto.get("avisos_datos"):
        linea1 += (" Aviso de datos impreso en el resumen y el "
                   "anexo.")
    linea2 = (f"Recorte: {recorte} · Exportado el "
              f"{foto.get('exportada_texto')} · {texto_personales} "
              "Documento congelado: no cambia aunque los datos "
              "cambien después.")
    lineas = []
    for linea in (linea1, linea2):
        lineas.extend(_envolver(_llano(linea, "el pie del documento"),
                                ANCHO_UTIL - 150, 7.5))
    if len(lineas) > 4:
        # Pie acotado a su zona; el detalle entero va en el anexo,
        # declarado aquí mismo para no fingir que esto es todo.
        lineas = lineas[:3] + [
            "Procedencia, frescura y recorte enteros en el anexo."]
    return lineas


# ------------------------------------------------------------- anexo

def _anexo(doc: _Documento, foto: dict) -> None:
    doc.nueva_pagina("Anexo")
    doc.parrafo("Anexo de detalle", 15, True, ACENTO)
    doc.parrafo(
        "El detalle detrás del resumen, con su total y su muestra "
        "declarados: la muestra no finge ser el todo.", 9,
        color=SUAVE)
    doc.y -= 6
    detalle = foto.get("detalle") or {}
    doc.titulo_seccion("Detalle del recorte")
    if detalle.get("titulo"):
        doc.parrafo(_llano(detalle["titulo"], "el título del detalle"),
                    10, True)
    if detalle.get("declaracion"):
        doc.parrafo(_llano(detalle["declaracion"],
                           "la declaración del detalle"), 9)
    if detalle.get("suma_medida") is not None:
        medida = detalle.get("medida_llana") or detalle.get("medida") \
            or "la medida"
        suma = _numero(detalle["suma_medida"],
                       0 if float(detalle["suma_medida"]).is_integer()
                       else 2)
        if detalle.get("formato") == "moneda":
            suma += " €"
        doc.parrafo(
            _llano(f"Suma de {medida} sobre todas las filas "
                   f"filtradas: {suma}.", "la suma del detalle"),
            9, True)
    columnas_detalle = detalle.get("columnas") or []
    nombres = [c.get("nombre") for c in columnas_detalle]
    tipos = {c.get("nombre"): c.get("tipo") for c in columnas_detalle}
    filas = [[_llano(_valor_celda(fila.get(nombre), tipos.get(nombre)),
                      "una celda del detalle")
              for nombre in nombres]
             for fila in detalle.get("filas") or []
             if isinstance(fila, dict)]
    if nombres:
        doc.y -= 4
        doc.tabla([_llano(nombre, "una columna del detalle")
                   for nombre in nombres], filas)
    # Cifras exactas de cada gráfico (la imagen no es la cifra).
    graficos = [p for p in foto.get("piezas") or []
                if (p.get("datos") or {}).get("tabla_exacta")
                or (p.get("datos") or {}).get("puntos")]
    if graficos:
        doc.titulo_seccion("Cifras exactas de los gráficos")
        for pieza in graficos:
            doc.parrafo(_titulo_pieza(pieza), 10, True)
            datos = pieza.get("datos") or {}
            if datos.get("resumen"):
                doc.parrafo(_llano(datos["resumen"],
                                   "el resumen de un gráfico"),
                            8.5, color=SUAVE)
            tabla = datos.get("tabla_exacta") or {}
            columnas = [c.get("nombre")
                        for c in tabla.get("columnas") or []]
            if columnas and tabla.get("filas"):
                filas_g = [[_llano(_valor_celda(fila.get(nombre)),
                                    "una cifra exacta")
                            for nombre in columnas]
                           for fila in tabla["filas"]
                           if isinstance(fila, dict)]
                doc.tabla([_llano(c, "una columna de cifras exactas")
                           for c in columnas], filas_g)
            else:
                for linea in _leyenda_grafico(pieza):
                    doc.parrafo(linea, 8.5, sangria=10)
            doc.y -= 4
    # Tablas de piezas que no son el detalle del recorte.
    tablas = [p for p in foto.get("piezas") or []
              if p.get("tipo") == "tabla"
              and p.get("id") != detalle.get("pieza_id")
              and (p.get("datos") or {}).get("columnas")]
    if tablas:
        doc.titulo_seccion("Tablas del panel")
        for pieza in tablas:
            doc.parrafo(_titulo_pieza(pieza), 10, True)
            datos = pieza.get("datos") or {}
            if datos.get("resumen"):
                doc.parrafo(_llano(datos["resumen"],
                                   "el resumen de una tabla"),
                            8.5, color=SUAVE)
            columnas = datos.get("columnas") or []
            nombres_t = [c.get("nombre") for c in columnas]
            tipos_t = {c.get("nombre"): c.get("tipo")
                       for c in columnas}
            filas_t = [[_llano(_valor_celda(fila.get(nombre),
                                            tipos_t.get(nombre)),
                                "una celda de tabla")
                        for nombre in nombres_t]
                       for fila in datos.get("filas") or []
                       if isinstance(fila, dict)]
            doc.tabla([_llano(n, "una columna de tabla")
                       for n in nombres_t], filas_t)
            if pieza.get("declaracion"):
                doc.parrafo(_llano(pieza["declaracion"],
                                   "la declaración de una pieza"),
                            8.5, color=SUAVE)
            doc.y -= 4
    # Comparación contra foto histórica, entera.
    comparacion = foto.get("comparacion_foto")
    if comparacion:
        doc.titulo_seccion("Comparación contra la foto histórica")
        doc.parrafo(_llano(comparacion.get("declaracion") or "",
                           "la declaración de la comparación"), 9)
        doc.parrafo("Recorte de hoy: " + _llano(
            " · ".join(comparacion.get("recorte_vivo") or []),
            "el recorte de hoy"), 8.5, color=SUAVE)
        doc.parrafo("Recorte de la foto: " + _llano(
            " · ".join(comparacion.get("recorte_foto") or []),
            "el recorte de la foto"), 8.5, color=SUAVE)
        filas_c = []
        for fila in comparacion.get("filas") or []:
            hoy = (fila.get("hoy") or {}).get("cifra") or {}
            foto_cifra = (fila.get("foto") or {}).get("cifra") or {}
            diferencia = (fila.get("diferencia") or {}).get("texto")
            filas_c.append([
                _llano(fila.get("titulo") or "", "una pieza comparada"),
                _llano(hoy.get("valor_formateado") or "Sin cifra única",
                       "la cifra de hoy"),
                _llano(foto_cifra.get("valor_formateado")
                       or "Sin cifra única", "la cifra de la foto"),
                _llano(diferencia or fila.get("declaracion")
                       or "No se resta", "la diferencia"),
            ])
        doc.y -= 4
        doc.tabla(["Pieza", "Hoy", "Foto histórica", "Diferencia"],
                  filas_c)
    # Procedencia y frescura completas.
    doc.titulo_seccion("Procedencia y frescura")
    alcance = foto.get("alcance") or {}
    if alcance.get("declaracion"):
        doc.parrafo(_llano(alcance["declaracion"],
                           "la declaración de alcance"), 9)
    for salida in foto.get("salidas") or []:
        doc.parrafo(_llano(f"Salida «{salida.get('salida')}»",
                           "una salida"), 10, True)
        if salida.get("periodo"):
            doc.parrafo(_llano(f"Periodo de los datos: "
                               f"{salida['periodo']}.",
                               "el periodo de los datos"),
                        8.5, color=SUAVE)
        if salida.get("frescura"):
            doc.parrafo(_llano(f"Frescura: {salida['frescura']}",
                               "la frescura"), 8.5)
        if salida.get("ejecutado_texto"):
            doc.parrafo(_llano("Ejecutado el "
                               f"{salida['ejecutado_texto']}.",
                               "la fecha de ejecución"), 8.5)
        elif salida.get("estado_codigo") == "sin_ejecutar":
            doc.parrafo("Sin ejecutar: no hay cifras de hoy de esta "
                        "salida.", 8.5, True)
        for fuente in salida.get("fuentes") or []:
            texto = f"Fuente «{fuente.get('nombre')}»"
            if fuente.get("de_donde"):
                texto += f" ({fuente['de_donde']})"
            if fuente.get("sin_cargar"):
                texto += ": aún sin cargar."
            elif fuente.get("llegada_texto"):
                texto += f": llegó el {fuente['llegada_texto']}."
            if fuente.get("tarde"):
                texto += " Llega tarde."
            if fuente.get("num_filas") is not None:
                texto += f" {_numero(fuente['num_filas'])} filas."
            doc.parrafo(_llano(texto, "una fuente"), 8.5, sangria=10)
        for aviso in salida.get("avisos") or []:
            doc.parrafo(_llano("Aviso: " + aviso, "un aviso de datos"),
                        8.5, True, NIVELES["ambar"], sangria=10)
        if salida.get("procedencia"):
            doc.parrafo(_llano(salida["procedencia"],
                               "la procedencia de una salida"),
                        8.5, color=SUAVE)
        doc.y -= 4
    # Procedencia por pieza, agrupando las idénticas (las de
    # arranque comparten la de su salida): entera una vez con las
    # piezas que la comparten, no repetida por cada tarjeta.
    por_procedencia: dict[str, list[str]] = {}
    for pieza in foto.get("piezas") or []:
        if pieza.get("procedencia"):
            por_procedencia.setdefault(
                pieza["procedencia"], []).append(_titulo_pieza(pieza))
    for procedencia, titulos in por_procedencia.items():
        doc.parrafo(
            _llano(" · ".join(titulos) + ": " + procedencia,
                   "la procedencia de una pieza"),
            8.5, color=SUAVE)
    if foto.get("avisos_datos"):
        doc.titulo_seccion("Avisos de datos al exportar")
        for aviso in foto["avisos_datos"]:
            doc.parrafo(_llano(aviso, "un aviso de datos"), 9, True,
                        NIVELES["ambar"])
        doc.parrafo("Se exportó confirmando estos avisos; el "
                    "documento los lleva impresos.", 9)
    personales = foto.get("personales") or {}
    doc.titulo_seccion("Datos personales")
    if personales.get("declaracion"):
        doc.parrafo(_llano(personales["declaracion"],
                           "la declaración de personales"), 9,
                    bool(personales.get("incluidas")))
    if personales.get("criterio"):
        doc.parrafo(_llano(personales["criterio"],
                           "el criterio de personales"),
                    8.5, color=SUAVE)
    limites = foto.get("limites") or {}
    if limites.get("declaracion"):
        doc.titulo_seccion("Límites declarados")
        doc.parrafo(_llano(limites["declaracion"],
                           "la declaración de límites"), 8.5,
                    color=SUAVE)
    if foto.get("declaracion_archivo_local"):
        doc.parrafo(_llano(foto["declaracion_archivo_local"],
                           "la declaración de archivo local"),
                    8.5, color=SUAVE)


# ------------------------------------------------------------ entrada

def escribir_pdf_panel(
    foto: dict,
    titulo: str,
    imagenes_png: dict[str, bytes] | None = None,
    imagenes_descartadas: set[str] | None = None,
) -> bytes:
    """PDF resumen + anexo desde la foto G1, sin recalcular nada.

    Args:
        foto: foto de exportación compuesta en servidor (G1).
        titulo: título del documento elegido en la ventana.
        imagenes_png: PNG del cliente por id de pieza gráfico.
        imagenes_descartadas: piezas cuya imagen se descartó en
            servidor (inválida o columna personal oculta), para
            declararlo en su hueco.

    Returns:
        Bytes del PDF A4 apaisado con pie en cada página.

    Raises:
        ValueError: en llano si el título viene vacío o un texto
            trae un carácter que WinAnsi no puede escribir.
    """
    if not isinstance(titulo, str) or not titulo.strip():
        raise ValueError(
            "Pon un título al documento antes de exportar el PDF: "
            "no se ha generado nada.")
    titulo = _llano(titulo.strip(), "el título del documento")
    imagenes: dict[str, tuple | None] = {}
    descartadas = set(imagenes_descartadas or set())
    for pieza_id, png in (imagenes_png or {}).items():
        decodificada = decodificar_png(png)
        if decodificada is None:
            descartadas.add(pieza_id)
        else:
            imagenes[pieza_id] = decodificada
    doc = _Documento(_pie_lineas(foto))
    proyecto = (foto.get("proyecto") or {}).get("nombre") or ""
    panel = (foto.get("panel") or {}).get("nombre") or ""
    contexto = foto.get("contexto") or {}
    # Cabecera del resumen.
    doc.parrafo(titulo, 17, True, ACENTO)
    doc.parrafo(_llano(
        f"Proyecto «{proyecto}» · Panel «{panel}» · Exportado el "
        f"{foto.get('exportada_texto')}", "la cabecera del documento"),
        9, color=SUAVE)
    recorte = " · ".join(contexto.get("recorte_declarado") or [])
    if recorte:
        doc.parrafo(_llano("Recorte puesto: " + recorte,
                           "el recorte declarado"), 9, True)
    alcance = foto.get("alcance") or {}
    if alcance.get("tipo_panel") != "arranque" \
            and alcance.get("declaracion"):
        doc.parrafo(_llano(alcance["declaracion"],
                           "la declaración de alcance"),
                    8.5, color=SUAVE)
    for aviso in foto.get("avisos_datos") or []:
        doc.parrafo(_llano("Aviso de datos: " + aviso,
                           "un aviso de datos"),
                    9, True, NIVELES["ambar"])
    personales = foto.get("personales") or {}
    if personales.get("incluidas"):
        doc.parrafo(_llano(
            "Columnas personales incluidas porque se pidió "
            "expresamente: " + ", ".join(personales["incluidas"]) + ".",
            "la declaración de personales"),
            9, True, NIVELES["rojo"])
    elif personales.get("ocultadas"):
        doc.parrafo(_llano(
            "Columnas personales ocultadas: "
            + ", ".join(personales["ocultadas"])
            + ". Sus valores no viajan en este documento.",
            "la declaración de personales"), 8.5, color=SUAVE)
    doc.y -= 6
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
        ancho_caja = fraccion * ANCHO_UTIL - 8
        caja = _caja_pieza(doc, foto, pieza, ancho_caja, imagenes,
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
    for fila in filas:
        alto_fila = max(caja.alto for caja in fila)
        if alto_fila > TOPE_CONTENIDO - SUELO_CONTENIDO - 26:
            for caja in fila:
                ancho_caja = caja.fraccion * ANCHO_UTIL - 8
                if doc.y - min(caja.alto, 120) < SUELO_CONTENIDO:
                    doc.nueva_pagina()
                    doc.parrafo(
                        f"Resumen (continuación) · {titulo}", 11,
                        True, ACENTO)
                    doc.y -= 4
                _dibujar_caja_larga(
                    doc, caja, MARGEN, ancho_caja,
                    f"Resumen (continuación) · {titulo}")
                doc.y -= 8
            continue
        if doc.y - alto_fila < SUELO_CONTENIDO:
            doc.nueva_pagina()
            doc.parrafo(f"Resumen (continuación) · {titulo}", 11,
                        True, ACENTO)
            if recorte:
                doc.parrafo(_llano("Recorte puesto: " + recorte,
                                   "el recorte declarado"),
                            8.5, color=SUAVE)
            doc.y -= 4
        x = MARGEN
        for caja in fila:
            ancho_caja = caja.fraccion * ANCHO_UTIL - 8
            _dibujar_caja(doc, caja, x, doc.y, ancho_caja, alto_fila)
            x += caja.fraccion * ANCHO_UTIL
        doc.y -= alto_fila + 8
    _anexo(doc, foto)
    return doc.cerrar()
