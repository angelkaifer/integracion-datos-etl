"""HTML congelado autónomo del panel (F5 Grupo 4, D6 A).

Escritor puro: viste la foto de exportación G1 tal cual, sin
recalcular ninguna cifra ni redeclarar recorte o frescura por otro
camino. Un solo archivo estático, sin JavaScript y sin red: el
estilo va incrustado en el propio archivo, las imágenes de gráfico
incrustadas como datos y ningún enlace a ninguna parte. Se abre en
cualquier navegador sin ETLMaster y con la red cortada, hoy y
dentro de diez años, porque no ejecuta nada ni llama a casa.

Todo texto de datos, título o foto se escapa como texto HTML: un
valor con ``<script>`` en los datos es texto visible e inerte,
nunca código, y un valor con forma de URL sale como texto
escapado, nunca como enlace (matriz G6 P11). Las rutas del
equipo se omiten declaradas y la procedencia ya llega sin URLs
desde la foto. Los gráficos llegan como imagen PNG del
cliente en claro (D4 A, como el documento PNG de G3) y se
incrustan re-codificados desde sus píxeles validados: solo
píxeles, sin metadatos ni contenido ajeno disfrazado. Título,
resumen, leyenda y cifras exactas los escribe este módulo desde
la foto; sin imagen válida la pieza entra con su leyenda exacta y
la declaración de que va sin imagen: nunca hueco mudo.

El detalle va como tabla de la muestra de la foto con su total
del recorte, el total real de la salida, las filas que el recorte
deja fuera y la suma de la medida declarados: la muestra no finge
ser el todo (las filas completas son de CSV/Excel, G5/D3).
"""
import base64
import html
import struct
import zlib
from typing import Any

from etlmaster.dashboard_exportacion import sin_rutas
from etlmaster.dashboard_exportacion_pdf import (
    _numero,
    _valor_celda,
    decodificar_png,
)

# Estilo fijo del documento: ningún dato entra aquí. Fondo papel
# claro y tinta oscura siempre (documento en claro, como G3),
# pila de fuentes del sistema (sin fuentes web: sin red), rejilla
# de 12 como el panel y una columna en móvil estrecho, tablas que
# desplazan dentro de su caja y estilo de impresión legible.
_ESTILO = """
*{box-sizing:border-box}
body{margin:0;background:#fbfbf9;color:#1c2b33;
font-family:system-ui,-apple-system,"Segoe UI",Roboto,
"Helvetica Neue",Arial,sans-serif;line-height:1.45}
.documento{max-width:1180px;margin:0 auto;padding:28px 22px 36px}
h1{font-size:1.7rem;line-height:1.2;margin:.1rem 0 .4rem;
overflow-wrap:anywhere}
h2{font-size:1.15rem;margin:1.6rem 0 .5rem;color:#0d5c63}
h3{font-size:1rem;margin:.1rem 0 .45rem;color:#0d5c63;
overflow-wrap:anywhere}
p{margin:.35rem 0;overflow-wrap:anywhere}
.meta{color:#54676e}
.recorte{margin:.4rem 0 .2rem;padding-left:1.2rem}
.aviso{background:#fff4d6;border:2px solid #b45309;
border-radius:10px;padding:10px 14px;margin:14px 0}
.aviso p{font-weight:600}
.rejilla{display:grid;grid-template-columns:repeat(12,1fr);
gap:14px;margin-top:18px}
.pieza{background:#fff;border:1.5px solid #cfdadd;
border-radius:12px;padding:14px 16px;min-width:0}
.pieza.rota{background:#fff4d6;border-color:#b45309}
.pieza.alerta-verde{border-color:#1d7a3a}
.pieza.alerta-ambar{background:#fff8e6;border-color:#b45309}
.pieza.alerta-rojo{background:#fdf0ef;border-color:#b3261e}
.cifra{font-size:2.1rem;font-weight:700;line-height:1.15;
overflow-wrap:anywhere}
.suave{color:#54676e}
.negrita{font-weight:700}
.semaforo-verde{color:#1d7a3a;font-weight:700}
.semaforo-ambar{color:#92400e;font-weight:700}
.semaforo-rojo{color:#b3261e;font-weight:700}
img.grafico{display:block;max-width:100%;height:auto;
background:#fff;margin:.3rem auto}
.leyenda{margin:.4rem 0;padding-left:1.2rem}
.tabla-caja{overflow-x:auto;margin:.5rem 0}
table{border-collapse:collapse;min-width:100%;
font-size:.93rem}
th,td{border:1px solid #cfdadd;padding:5px 9px;text-align:left;
vertical-align:top;overflow-wrap:anywhere}
th{background:#eef4f4}
caption{text-align:left;font-weight:700;padding:.3rem 0}
footer{border-top:2px solid #cfdadd;margin-top:28px;
padding-top:14px}
footer h2{margin-top:.2rem}
ul{margin:.35rem 0;padding-left:1.2rem}
@media (max-width:720px){
.documento{padding:18px 12px 28px}
.rejilla{grid-template-columns:1fr}
.pieza{grid-column:1/-1 !important}
h1{font-size:1.4rem}
.cifra{font-size:1.8rem}
}
@media print{
body{background:#fff}
.documento{max-width:none;padding:0}
.pieza,.aviso{break-inside:avoid}
.tabla-caja{overflow:visible}
table{font-size:.85rem}
footer{break-inside:auto}
}
@page{size:A4 landscape;margin:14mm}
""".strip()


def _e(valor: Any) -> str:
    """Texto de datos listo para HTML: escapado e inerte.

    Sin rutas del equipo (declaradas omitidas, como en la foto),
    sin caracteres de control y con todo lo demás escapado:
    ``<script>`` en un dato sale como texto visible y una URL de
    los datos sale como texto escapado, nunca como enlace
    (corrección QA final2 0.11.157 P11; la procedencia ya llega
    sin URLs desde la foto).
    """
    texto = str(valor if valor is not None else "")
    texto = sin_rutas(texto)
    texto = "".join(
        caracter for caracter in texto
        if caracter in "\n\t" or ord(caracter) >= 0x20
        and ord(caracter) != 0x7F)
    return html.escape(texto, quote=True)


def _parrafos(texto: Any, clase: str = "") -> str:
    """Texto entero en párrafos, sin truncar ni perder saltos."""
    atributo = f' class="{clase}"' if clase else ""
    partes = [parte.strip() for parte in str(texto or "").split("\n")]
    return "".join(
        f"<p{atributo}>{_e(parte)}</p>" for parte in partes if parte)


def _titulo_pieza(pieza: dict) -> str:
    datos = pieza.get("datos") or {}
    extras = datos.get("extras") or {}
    return str(extras.get("titulo_visible") or pieza.get("titulo")
               or "Pieza")


def _leyenda_grafico(pieza: dict) -> list[str]:
    """Leyenda textual con valores exactos de la foto, no del píxel.

    Misma lectura que PDF/PNG, en UTF-8: los símbolos de pantalla
    se escriben tal cual escapados, sin rechazo de fuente.
    """
    datos = pieza.get("datos") or {}
    tabla = datos.get("tabla_exacta") or {}
    filas = tabla.get("filas") or []
    columnas = [c.get("nombre") for c in tabla.get("columnas") or []]
    lineas = []
    if filas and len(columnas) >= 2:
        for fila in filas:
            if not isinstance(fila, dict):
                continue
            partes = [_valor_celda(fila.get(nombre))
                      for nombre in columnas]
            lineas.append(": ".join(p for p in partes if p != ""))
        return lineas
    for punto in datos.get("puntos") or []:
        if isinstance(punto, dict):
            texto = f"{punto.get('x')}: {_valor_celda(punto.get('y'))}"
            if punto.get("serie"):
                texto += f" ({punto['serie']})"
            lineas.append(texto)
    return lineas


def _tabla_html(columnas: list, filas: list, tipos: dict | None = None,
                titulo: str = "") -> str:
    """Tabla entera escapada, dentro de su caja desplazable."""
    tipos = tipos or {}
    nombres = [str(nombre) for nombre in columnas if nombre is not None]
    if not nombres:
        return ""
    cabecera = "".join(f"<th scope=\"col\">{_e(nombre)}</th>"
                       for nombre in nombres)
    cuerpo = []
    for fila in filas or []:
        if not isinstance(fila, dict):
            continue
        celdas = "".join(
            f"<td>{_e(_valor_celda(fila.get(nombre), tipos.get(nombre, '')))}</td>"
            for nombre in nombres)
        cuerpo.append(f"<tr>{celdas}</tr>")
    pie = f"<caption>{_e(titulo)}</caption>" if titulo else ""
    return (f'<div class="tabla-caja"><table>{pie}'
            f"<thead><tr>{cabecera}</tr></thead>"
            f"<tbody>{''.join(cuerpo)}</tbody></table></div>")


def _codificar_png_rgb(ancho: int, alto: int, rgb: bytes) -> bytes:
    """PNG RGB desde píxeles validados, sin metadatos de texto."""

    def trozo(clase: bytes, cuerpo: bytes) -> bytes:
        return (struct.pack(">I", len(cuerpo)) + clase + cuerpo
                + struct.pack(">I", zlib.crc32(clase + cuerpo)
                              & 0xFFFFFFFF))

    paso = ancho * 3
    crudo = b"".join(
        b"\x00" + rgb[fila * paso:(fila + 1) * paso]
        for fila in range(alto))
    return (b"\x89PNG\r\n\x1a\n"
            + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto,
                                         8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(crudo, 6))
            + trozo(b"IEND", b""))


def _imagen_incrustada(png_crudo: bytes | None) -> str | None:
    """Imagen del cliente como datos incrustados, o None.

    Se decodifica y se re-codifica desde los píxeles: lo que
    entra en el archivo son píxeles comprobados, nunca los bytes
    crudos del cliente (un contenido disfrazado de PNG no cuela).
    """
    if not png_crudo:
        return None
    decodificada = decodificar_png(png_crudo)
    if decodificada is None:
        return None
    ancho, alto, rgb = decodificada
    codificada = _codificar_png_rgb(ancho, alto, rgb)
    return ("data:image/png;base64,"
            + base64.b64encode(codificada).decode("ascii"))


def _ancho_pieza(pieza: dict) -> int:
    posicion = pieza.get("posicion") or {}
    try:
        ancho = int(posicion.get("ancho") or 4)
    except (TypeError, ValueError):
        ancho = 4
    return min(max(ancho, 2), 12)


def _pieza_html(foto: dict, pieza: dict,
                imagenes: dict[str, bytes],
                descartadas: set[str]) -> str:
    datos = pieza.get("datos") or {}
    tipo = pieza.get("tipo")
    titulo = _titulo_pieza(pieza)
    clases = ["pieza"]
    cuerpo: list[str] = [f"<h3>{_e(titulo)}</h3>"]
    if pieza.get("aviso_en_su_hueco"):
        clases.append("rota")
        cuerpo.append(
            f'<p class="negrita">Aviso: '
            f'{_e(pieza["aviso_en_su_hueco"])}</p>')
    elif tipo == "indicador" or datos.get("valor") is not None:
        cifra = pieza.get("cifra") or {}
        valor = cifra.get("valor_formateado") or datos.get(
            "valor_formateado")
        if valor is None and datos.get("valor") is not None:
            valor = _numero(datos["valor"], datos.get("decimales") or 0)
        cuerpo.append(
            f'<p class="cifra">{_e(valor if valor is not None else "Sin cifra")}</p>')
        etiqueta = cifra.get("etiqueta") or datos.get("etiqueta")
        if etiqueta:
            cuerpo.append(_parrafos(etiqueta, "suave"))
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
                cuerpo.append(_parrafos(texto.strip(), "suave"))
        semaforo = datos.get("semaforo")
        if semaforo:
            nivel = str(semaforo.get("nivel") or "")
            palabra = {"verde": "Verde", "ambar": "Ámbar",
                       "rojo": "Rojo"}.get(nivel, nivel)
            clase = f"semaforo-{nivel}" if nivel in (
                "verde", "ambar", "rojo") else "negrita"
            cuerpo.append(
                f'<p class="{clase}">Semáforo: {_e(palabra)}</p>')
        if datos.get("resumen"):
            cuerpo.append(_parrafos(datos["resumen"], "suave"))
    elif tipo == "grafico" or datos.get("puntos") is not None:
        incrustada = _imagen_incrustada(imagenes.get(pieza["id"]))
        if incrustada:
            cuerpo.append(
                f'<img class="grafico" src="{incrustada}" '
                f'alt="Gráfico «{_e(titulo)}»">')
        resumen = (datos.get("extras") or {}).get("resumen_corto") \
            or datos.get("resumen")
        if resumen:
            cuerpo.append(_parrafos(resumen, "suave"))
        tabla = datos.get("tabla_exacta") or {}
        columnas = [c.get("nombre")
                    for c in tabla.get("columnas") or []]
        if columnas and tabla.get("filas"):
            cuerpo.append(_tabla_html(
                columnas, tabla["filas"],
                titulo="Leyenda con valores exactos"))
        else:
            leyenda = _leyenda_grafico(pieza)
            if leyenda:
                cuerpo.append(
                    '<p class="negrita">Leyenda con valores:</p>'
                    '<ul class="leyenda">'
                    + "".join(f"<li>{_e(linea)}</li>"
                              for linea in leyenda)
                    + "</ul>")
        if not incrustada:
            if pieza["id"] in descartadas or imagenes.get(pieza["id"]):
                cuerpo.append(_parrafos(
                    "La imagen de este gráfico no se ha podido "
                    "incrustar (no era una imagen válida o la pieza "
                    "agrupa una columna personal oculta); van sus "
                    "cifras exactas en la leyenda.", "suave"))
            else:
                cuerpo.append(_parrafos(
                    "Sin imagen de este gráfico en el documento; "
                    "van sus cifras exactas en la leyenda.", "suave"))
    elif tipo == "alerta" or datos.get("mensaje"):
        nivel = str(datos.get("nivel") or "ambar")
        if nivel in ("verde", "ambar", "rojo"):
            clases.append(f"alerta-{nivel}")
        palabra = {"verde": "Verde", "ambar": "Ámbar",
                   "rojo": "Rojo"}.get(nivel, nivel)
        clase = f"semaforo-{nivel}" if nivel in (
            "verde", "ambar", "rojo") else "negrita"
        cuerpo.append(
            f'<p class="{clase}">{_e(palabra)} · '
            f'{_e(datos.get("mensaje") or "")}</p>')
        if datos.get("detalle"):
            cuerpo.append(_parrafos(datos["detalle"]))
        if datos.get("valor") is not None:
            texto = f"Valor: {_valor_celda(datos['valor'])}"
            if datos.get("umbral") is not None:
                texto += f" · Umbral: {_valor_celda(datos['umbral'])}"
            cuerpo.append(_parrafos(texto, "suave"))
    elif tipo == "texto" or datos.get("texto"):
        cuerpo.append(_parrafos(datos.get("texto") or ""))
    elif tipo == "tabla" or datos.get("filas") is not None:
        if datos.get("resumen"):
            cuerpo.append(_parrafos(datos["resumen"], "suave"))
        detalle = foto.get("detalle") or {}
        if detalle.get("pieza_id") == pieza["id"] \
                and detalle.get("declaracion"):
            cuerpo.append(_parrafos(detalle["declaracion"]))
            if detalle.get("suma_medida") is not None:
                medida = detalle.get("medida_llana") or detalle.get(
                    "medida") or "la medida"
                suma = _numero(
                    detalle["suma_medida"],
                    0 if float(detalle["suma_medida"]).is_integer()
                    else 2)
                if detalle.get("formato") == "moneda":
                    suma += " €"
                cuerpo.append(
                    f'<p class="negrita">Suma de {_e(medida)} sobre '
                    f'todas las filas filtradas: {_e(suma)}.</p>')
            cuerpo.append(_parrafos(
                "Las filas de la muestra van en la tabla "
                "«Detalle del recorte» de este documento.", "suave"))
        else:
            columnas_datos = datos.get("columnas") or []
            columnas = [c.get("nombre") for c in columnas_datos]
            tipos = {c.get("nombre"): c.get("tipo")
                     for c in columnas_datos}
            filas = datos.get("filas") or []
            if filas and columnas:
                cuerpo.append(_tabla_html(columnas, filas, tipos))
            elif not filas:
                cuerpo.append(_parrafos(
                    "Sin filas que enseñar.", "suave"))
    elif tipo == "filtro":
        cuerpo.append(_parrafos(
            datos.get("texto") or datos.get("resumen")
            or "Filtro puesto en la vista."))
    else:
        cuerpo.append(_parrafos(
            datos.get("resumen") or datos.get("texto")
            or "Pieza sin cifra única que congelar; su procedencia "
               "va en el pie de este documento."))
    if pieza.get("declaracion"):
        cuerpo.append(_parrafos(pieza["declaracion"], "suave"))
    alcance = foto.get("alcance") or {}
    if alcance.get("tipo_panel") != "arranque" \
            and pieza.get("procedencia"):
        cuerpo.append(_parrafos(
            "Procedencia: " + str(pieza["procedencia"]), "suave"))
    return (f'<section class="{" ".join(clases)}" '
            f'style="grid-column:span {_ancho_pieza(pieza)}">'
            + "".join(cuerpo) + "</section>")


def _detalle_html(foto: dict) -> str:
    detalle = foto.get("detalle") or {}
    if not detalle.get("declaracion") \
            and not detalle.get("filas"):
        return ""
    partes = ["<h2>Detalle del recorte</h2>"]
    if detalle.get("titulo"):
        partes.append(f'<p class="negrita">{_e(detalle["titulo"])}</p>')
    if detalle.get("declaracion"):
        partes.append(_parrafos(detalle["declaracion"]))
    if detalle.get("suma_medida") is not None:
        medida = detalle.get("medida_llana") or detalle.get(
            "medida") or "la medida"
        suma = _numero(detalle["suma_medida"],
                       0 if float(detalle["suma_medida"]).is_integer()
                       else 2)
        if detalle.get("formato") == "moneda":
            suma += " €"
        partes.append(
            f'<p class="negrita">Suma de {_e(medida)} sobre todas '
            f'las filas filtradas: {_e(suma)}.</p>')
    columnas_datos = detalle.get("columnas") or []
    columnas = [c.get("nombre") for c in columnas_datos]
    tipos = {c.get("nombre"): c.get("tipo") for c in columnas_datos}
    if columnas and detalle.get("filas"):
        partes.append(_tabla_html(
            columnas, detalle["filas"], tipos,
            titulo="Filas de la muestra declarada"))
    elif columnas:
        partes.append(_parrafos(
            "La muestra no lleva filas que enseñar.", "suave"))
    return "<section>" + "".join(partes) + "</section>"


def _comparacion_html(foto: dict) -> str:
    comparacion = foto.get("comparacion_foto")
    if not comparacion:
        return ""
    partes = ["<h2>Comparación contra la foto histórica</h2>"]
    if comparacion.get("declaracion"):
        partes.append(_parrafos(comparacion["declaracion"]))
    partes.append(_parrafos(
        "Recorte de hoy: "
        + " · ".join(comparacion.get("recorte_vivo") or []), "suave"))
    partes.append(_parrafos(
        "Recorte de la foto: "
        + " · ".join(comparacion.get("recorte_foto") or []), "suave"))
    filas = []
    for fila in comparacion.get("filas") or []:
        hoy = (fila.get("hoy") or {}).get("cifra") or {}
        foto_cifra = (fila.get("foto") or {}).get("cifra") or {}
        diferencia = (fila.get("diferencia") or {}).get("texto")
        filas.append({
            "Pieza": fila.get("titulo") or "",
            "Hoy": hoy.get("valor_formateado") or "Sin cifra única",
            "Foto histórica": foto_cifra.get("valor_formateado")
            or "Sin cifra única",
            "Diferencia": diferencia or fila.get("declaracion")
            or "No se resta",
        })
    if filas:
        partes.append(_tabla_html(
            ["Pieza", "Hoy", "Foto histórica", "Diferencia"], filas))
    return "<section>" + "".join(partes) + "</section>"


def _pie_html(foto: dict) -> str:
    """Pie entero: procedencia, frescura, recorte y personales."""
    partes = ["<h2>Procedencia y frescura</h2>"]
    alcance = foto.get("alcance") or {}
    if alcance.get("declaracion"):
        partes.append(_parrafos(alcance["declaracion"]))
    salidas = foto.get("salidas") or []
    if not salidas:
        partes.append(_parrafos(
            "Panel manual o de banco: cada pieza declara su "
            "procedencia en su caja."))
    for salida in salidas:
        partes.append(
            f'<p class="negrita">Salida «{_e(salida.get("salida"))}»</p>')
        if salida.get("periodo"):
            partes.append(_parrafos(
                f"Periodo de los datos: {salida['periodo']}.", "suave"))
        if salida.get("frescura"):
            partes.append(_parrafos(f"Frescura: {salida['frescura']}"))
        if salida.get("ejecutado_texto"):
            partes.append(_parrafos(
                f"Ejecutado el {salida['ejecutado_texto']}."))
        elif salida.get("estado_codigo") == "sin_ejecutar":
            partes.append(
                '<p class="negrita">Sin ejecutar: no hay cifras de '
                'hoy de esta salida.</p>')
        fuentes = salida.get("fuentes") or []
        if fuentes:
            lineas = []
            for fuente in fuentes:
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
                lineas.append(f"<li>{_e(texto)}</li>")
            partes.append("<ul>" + "".join(lineas) + "</ul>")
        for aviso in salida.get("avisos") or []:
            partes.append(
                f'<p class="semaforo-ambar">Aviso: {_e(aviso)}</p>')
        if salida.get("procedencia"):
            partes.append(_parrafos(salida["procedencia"], "suave"))
    # Procedencia por pieza, agrupando las idénticas (las de
    # arranque comparten la de su salida): entera una vez con las
    # piezas que la comparten, no repetida por cada tarjeta.
    por_procedencia: dict[str, list[str]] = {}
    for pieza in foto.get("piezas") or []:
        if pieza.get("procedencia"):
            por_procedencia.setdefault(
                pieza["procedencia"], []).append(_titulo_pieza(pieza))
    for procedencia, titulos in por_procedencia.items():
        partes.append(_parrafos(
            " · ".join(titulos) + ": " + procedencia, "suave"))
    if foto.get("avisos_datos"):
        partes.append("<h2>Avisos de datos al exportar</h2>")
        for aviso in foto["avisos_datos"]:
            partes.append(
                f'<p class="semaforo-ambar">{_e(aviso)}</p>')
        partes.append(_parrafos(
            "Se exportó confirmando estos avisos; el documento "
            "los lleva impresos."))
    contexto = foto.get("contexto") or {}
    recorte = contexto.get("recorte_declarado") or []
    if recorte:
        partes.append("<h2>Recorte</h2>")
        partes.append(
            '<ul class="recorte">'
            + "".join(f"<li>{_e(linea)}</li>" for linea in recorte)
            + "</ul>")
    personales = foto.get("personales") or {}
    partes.append("<h2>Datos personales</h2>")
    if personales.get("declaracion"):
        clase = "negrita" if personales.get("incluidas") else ""
        partes.append(_parrafos(personales["declaracion"], clase))
    if personales.get("criterio"):
        partes.append(_parrafos(personales["criterio"], "suave"))
    limites = foto.get("limites") or {}
    if limites.get("declaracion"):
        partes.append("<h2>Límites declarados</h2>")
        partes.append(_parrafos(limites["declaracion"], "suave"))
    partes.append(_parrafos(
        f"Exportado el {foto.get('exportada_texto')} "
        f"({foto.get('zona') or 'Europe/Madrid'}). Documento "
        "congelado local: no cambia aunque los datos cambien "
        "después y nadie se conecta a ETLMaster para verlo."))
    if foto.get("declaracion_archivo_local"):
        partes.append(_parrafos(
            foto["declaracion_archivo_local"], "suave"))
    return "<footer>" + "".join(partes) + "</footer>"


def escribir_html_panel(
    foto: dict,
    titulo: str,
    imagenes_png: dict[str, bytes] | None = None,
    imagenes_descartadas: set[str] | None = None,
) -> bytes:
    """HTML congelado autónomo desde la foto G1 (bytes UTF-8).

    Sin JavaScript, sin red y sin enlaces: estilo incrustado,
    imágenes de gráfico incrustadas re-codificadas desde píxeles
    validados y todo texto escapado. Las cifras salen de la foto,
    nunca de la imagen.
    """
    imagenes = imagenes_png or {}
    descartadas = imagenes_descartadas or set()
    proyecto = (foto.get("proyecto") or {}).get("nombre") or ""
    panel = (foto.get("panel") or {}).get("nombre") or ""
    contexto = foto.get("contexto") or {}
    recorte = contexto.get("recorte_declarado") or []
    personales = foto.get("personales") or {}
    cabecera = [f"<h1>{_e(titulo)}</h1>"]
    meta = " · ".join(parte for parte in (
        f"Proyecto «{proyecto}»" if proyecto else "",
        f"Panel «{panel}»" if panel else "",
        f"Exportado el {foto.get('exportada_texto')} "
        f"({foto.get('zona') or 'Europe/Madrid'})",
    ) if parte)
    cabecera.append(f'<p class="meta">{_e(meta)}</p>')
    if recorte:
        cabecera.append(
            '<p class="negrita">Recorte puesto:</p>'
            '<ul class="recorte">'
            + "".join(f"<li>{_e(linea)}</li>" for linea in recorte)
            + "</ul>")
    alcance = foto.get("alcance") or {}
    if alcance.get("tipo_panel") != "arranque" \
            and alcance.get("declaracion"):
        cabecera.append(_parrafos(alcance["declaracion"], "suave"))
    if foto.get("avisos_datos"):
        cabecera.append(
            '<div class="aviso"><p>Antes de leer, ten en '
            'cuenta:</p><ul>'
            + "".join(f"<li>{_e(aviso)}</li>"
                      for aviso in foto["avisos_datos"])
            + "</ul><p>Se exportó confirmando estos avisos; van "
              "impresos también en el pie.</p></div>")
    if personales.get("incluidas"):
        cabecera.append(
            '<div class="aviso"><p>Datos personales incluidos '
            'porque se pidió expresamente: '
            + _e(", ".join(personales["incluidas"]))
            + ". Quien reciba este archivo los verá.</p></div>")
    elif personales.get("ocultadas"):
        cabecera.append(_parrafos(
            "Personales ocultados: "
            + ", ".join(personales["ocultadas"])
            + ". Sus valores no viajan en este documento.", "suave"))
    cabecera.append(_parrafos(
        "Documento congelado: foto de la vista tal como se veía, "
        "con sus filtros y su fecha. No cambia aunque los datos "
        "cambien después; se abre sin ETLMaster y sin red, y "
        "nadie se conecta a tu programa.", "suave"))
    piezas = "".join(
        _pieza_html(foto, pieza, imagenes, descartadas)
        for pieza in foto.get("piezas") or [])
    documento = (
        "<!DOCTYPE html>\n"
        '<html lang="es">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, '
        'initial-scale=1">\n'
        f"<title>{_e(titulo)}</title>\n"
        f"<style>\n{_ESTILO}\n</style>\n</head>\n<body>\n"
        '<main class="documento">\n'
        + "".join(cabecera)
        + f'\n<div class="rejilla">{piezas}</div>\n'
        + _detalle_html(foto)
        + _comparacion_html(foto)
        + _pie_html(foto)
        + "\n</main>\n</body>\n</html>\n")
    return documento.encode("utf-8")
