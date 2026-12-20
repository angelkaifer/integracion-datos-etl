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


def _nivel_visto_mapa(datos: dict) -> dict:
    """Nivel del mapa mirado al exportar, sellado en la foto."""
    geo = (datos.get("extras") or {}).get("geo") or {}
    visto = geo.get("nivel_visto") or {}
    return visto if isinstance(visto, dict) else {}


def _titulo_pieza(pieza: dict) -> str:
    datos = pieza.get("datos") or {}
    extras = datos.get("extras") or {}
    titulo = str(extras.get("titulo_visible") or pieza.get("titulo")
                 or "Pieza")
    # Corrección 5 F8 G4 p.18: el título automático dice el
    # nivel mirado, como en la app; uno manual se respeta.
    nivel = _nivel_visto_mapa(datos).get("nivel")
    plural = {"comunidad": "comunidades", "provincia": "provincias",
              "municipio": "municipios"}.get(nivel)
    if plural:
        for otro in ("comunidades", "provincias", "municipios"):
            titulo = titulo.replace(
                f"Mapa por {otro}", f"Mapa por {plural}")
    return titulo


def _grupos_mapa(pieza: dict, datos: dict):
    """Territorios agregados al nivel que dice la pieza.

    Corrección 3 F8 G4 p.18: conclusión, leyenda y tabla exacta
    del mapa van al mismo nivel (comunidades si comunidades),
    sin mezclar municipios en la tabla de comunidades. Devuelve
    (nivel, singular, [(nombre, valor o None)], no_reconocidos)
    o None si no hay territorios geo.
    """
    geo = (datos.get("extras") or {}).get("geo") or {}
    territorios = geo.get("territorios") or []
    if not territorios:
        return None
    # Corrección 5 F8 G4 p.18: manda el nivel mirado sellado
    # en la foto (con su ámbito: provincias de la comunidad
    # mirada, municipios de la provincia mirada, como la
    # app). Sin sello (fotos viejas) se infiere del título,
    # como hasta ahora.
    visto = _nivel_visto_mapa(datos)
    if visto.get("nivel") in ("comunidad", "provincia", "municipio"):
        singular = visto["nivel"]
        nivel = singular.capitalize()
        if singular == "provincia" and visto.get("comunidad_codigo"):
            territorios = [
                t for t in territorios
                if str(t.get("comunidad_codigo") or "")
                == str(visto["comunidad_codigo"])]
        elif singular == "municipio" and visto.get("provincia_codigo"):
            territorios = [
                t for t in territorios
                if str(t.get("provincia_codigo") or "")
                == str(visto["provincia_codigo"])]
        if not territorios:
            return None
    else:
        titulo_mapa = str(pieza.get("titulo") or "").casefold()
        if "provincias" in titulo_mapa:
            nivel, singular = "Provincia", "provincia"
        elif "municipios" in titulo_mapa:
            nivel, singular = "Municipio", "municipio"
        else:
            nivel, singular = "Comunidad", "comunidad"
    agregacion = geo.get("agregacion") or "suma"
    grupos: dict[str, dict] = {}
    for territorio in territorios:
        if nivel == "Comunidad":
            codigo = (territorio.get("comunidad_codigo")
                      or territorio.get("codigo"))
            nombre_grupo = (territorio.get("comunidad_nombre")
                            or territorio.get("nombre"))
        elif nivel == "Provincia":
            codigo = (territorio.get("provincia_codigo")
                      or territorio.get("codigo"))
            nombre_grupo = (territorio.get("provincia_nombre")
                            or territorio.get("nombre"))
        else:
            codigo = territorio.get("codigo")
            nombre_grupo = territorio.get("nombre")
        if not codigo or not nombre_grupo:
            continue
        grupo = grupos.setdefault(str(codigo), {
            "x": str(nombre_grupo), "valor": None, "cuantos": 0})
        valor = territorio.get("valor")
        if valor is None:
            continue
        valor = float(valor)
        cuantos = float(territorio.get("cuantos") or 0)
        if grupo["valor"] is None:
            grupo["valor"] = valor
        elif agregacion in ("media", "porcentaje"):
            peso = grupo["cuantos"]
            grupo["valor"] = (
                (grupo["valor"] * peso + valor * cuantos)
                / (peso + cuantos) if peso + cuantos else valor)
        elif agregacion == "maximo":
            grupo["valor"] = max(grupo["valor"], valor)
        elif agregacion == "minimo":
            grupo["valor"] = min(grupo["valor"], valor)
        else:
            grupo["valor"] += valor
        grupo["cuantos"] += cuantos
    filas = sorted(
        ((grupo["x"], grupo["valor"]) for grupo in grupos.values()),
        key=lambda fila: -(fila[1] or 0))
    no_reconocidos = []
    if nivel == "Comunidad":
        for n in geo.get("no_reconocidos") or []:
            no_reconocidos.append((
                f"{n.get('nombre')} (sin sitio en el mapa: "
                f"{n.get('motivo') or 'no reconocido'})",
                n.get("valor")))
    return nivel, singular, filas, no_reconocidos


def _leyenda_grafico(pieza: dict) -> list[str]:
    """Leyenda textual con valores exactos de la foto, no del píxel.

    Misma lectura que PDF/PNG, en UTF-8: los símbolos de pantalla
    se escriben tal cual escapados, sin rechazo de fuente.
    """
    datos = pieza.get("datos") or {}
    if datos.get("tipo_grafico") == "mapa":
        grupos = _grupos_mapa(pieza, datos)
        if grupos:
            _nivel, _singular, filas_mapa, no_rec = grupos
            return [f"{nombre}: {_valor_celda(valor)}"
                    for nombre, valor in filas_mapa + no_rec]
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


def _conclusion_grafico(pieza: dict, datos: dict) -> str:
    """Conclusión en llano del gráfico (F8 G4, matriz p.6/18).

    Espejo de la conclusión que el lienzo enseña y anuncia
    (``conclusionGrafico`` en dashboard.js): se compone desde los
    mismos puntos exactos que lleva la leyenda, sin recalcular
    ninguna cifra nueva. Los empates se dicen enteros (corrección
    1 G4 p.6: «Málaga mayor» escondía a Granada empatada a
    1.500 €) y la dispersión concluye en llano (puntos, rangos y
    relación), nunca como categorías.
    """
    cifra_info = pieza.get("cifra") or {}
    decimales = cifra_info.get("decimales") or datos.get(
        "decimales") or 0
    moneda = cifra_info.get("moneda") or datos.get("moneda")

    def cifra(valor: Any) -> str:
        texto = _numero(valor, decimales)
        formato_y = (datos.get("extras") or {}).get("formato_y")
        if moneda == "EUR" or formato_y == "moneda":
            return texto + " €"
        if formato_y == "porcentaje":
            return texto + " %"
        return texto

    def numero_sin_relleno(valor: Any) -> str:
        """Hasta 2 decimales sin ceros de relleno, como la app
        (``maximumFractionDigits: 2``): 7,74 y 0,6, no 8 ni 0,60.
        Corrección 2 G4 p.6/18: la media del HTML redondeaba a
        enteros y no decía lo mismo que el resumen de la app."""
        texto = _numero(valor, 2)
        if "," in texto:
            texto = texto.rstrip("0").rstrip(",")
        return texto

    def cifra_dispersion(valor: Any) -> str:
        formato_y = (datos.get("extras") or {}).get("formato_y")
        texto = numero_sin_relleno(valor)
        if formato_y == "moneda" or moneda == "EUR":
            return texto + " €"
        if formato_y == "porcentaje":
            return texto + " %"
        return texto

    def nombre(punto: dict) -> str:
        base = str(punto.get("x"))
        serie = punto.get("serie")
        if serie and serie != pieza.get("titulo"):
            base += " · " + str(serie)
        return base

    def lista(nombres: list[str]) -> str:
        if len(nombres) <= 1:
            return nombres[0] if nombres else ""
        return ", ".join(nombres[:-1]) + " y " + nombres[-1]

    def extremo(pares, valor, etiqueta, cada="cada una"):
        """«A mayor (10 €)» o «A y B empatan como mayor
        (10 € cada una)» con todas las empatadas."""
        empatadas = [nombre(punto) for y, punto in pares
                     if y == valor]
        if len(empatadas) == 1:
            return f"{empatadas[0]} {etiqueta} ({cifra(valor)})"
        return (f"{lista(empatadas)} empatan como {etiqueta} "
                f"({cifra(valor)} {cada})")

    # Corrección 6 F8 G4 p.6/18: apiladas y calor concluyen
    # sobre todas las combinaciones reales (extras del
    # productor), no sobre las enseñadas en el gráfico, y
    # declaran cuántas se enseñan de cuántas. Espejo de la app.
    combinaciones = (datos.get("extras") or {}).get(
        "combinaciones")
    if datos.get("tipo_grafico") in (
            "mapa_calor", "barras_apiladas"):
        es_calor = datos.get("tipo_grafico") == "mapa_calor"
        ensenados = []
        for punto in datos.get("puntos") or []:
            valor_punto = ((punto.get("extras") or {}).get("valor")
                           if es_calor else punto.get("y"))
            if valor_punto is None:
                continue
            try:
                valor_punto = float(valor_punto)
            except (TypeError, ValueError):
                continue
            ensenados.append((
                f"{punto.get('x')} · "
                f"{punto.get('y') if es_calor else punto.get('serie')}",
                valor_punto))

        def extremo_real(extremo, etiqueta, etiqueta_empate=None):
            nombres = extremo["nombres"]
            if len(nombres) == 1:
                return (f"{nombres[0]} {etiqueta} "
                        f"({cifra(extremo['valor'])})")
            return (f"{lista(nombres)} empatan como "
                    f"{etiqueta_empate or etiqueta} "
                    f"({cifra(extremo['valor'])} cada una)")

        mayor = menor = None
        total = None
        nota = ""
        if combinaciones and combinaciones.get("mayor") \
                and combinaciones.get("menor"):
            mayor = {
                "valor": float(combinaciones["mayor"]["valor"]),
                "nombres": [f"{par[0]} · {par[1]}" for par in
                            combinaciones["mayor"]["nombres"]]}
            menor = {
                "valor": float(combinaciones["menor"]["valor"]),
                "nombres": [f"{par[0]} · {par[1]}" for par in
                            combinaciones["menor"]["nombres"]]}
            total = int(combinaciones["total"])
            if combinaciones.get("ensenadas", total) < total:
                nota = (f"; el gráfico enseña "
                        f"{_numero(combinaciones['ensenadas'])} de "
                        f"{_numero(total)} combinaciones")
        elif ensenados:
            mayor_y = max(v for _n, v in ensenados)
            menor_y = min(v for _n, v in ensenados)
            mayor = {"valor": mayor_y, "nombres": [
                n for n, v in ensenados if v == mayor_y]}
            menor = {"valor": menor_y, "nombres": [
                n for n, v in ensenados if v == menor_y]}
            total = len(ensenados)
        if mayor is None:
            return "Sin valores que resumir en el periodo que miras."
        palabra = ("combinación" if total == 1
                   else "combinaciones")
        if mayor["valor"] == menor["valor"]:
            return (f"Todas las combinaciones empatan a "
                    f"{cifra(mayor['valor'])} en {_numero(total)} "
                    f"{palabra}{nota}.")
        mayor_txt = extremo_real(
            mayor, "es la celda mayor" if es_calor else "mayor",
            "la celda mayor" if es_calor else "mayor")
        menor_txt = extremo_real(
            menor, "la celda menor" if es_calor else "menor")
        return (f"{mayor_txt}, {menor_txt} "
                f"en {_numero(total)} {palabra}{nota}.")
    puntos = []
    for punto in datos.get("puntos") or []:
        try:
            y = float(punto.get("y"))
        except (TypeError, ValueError):
            continue
        puntos.append((y, punto))
    if not puntos:
        return "Sin valores que resumir en el periodo que miras."
    mayor_y = max(y for y, _ in puntos)
    menor_y = min(y for y, _ in puntos)
    tipo = datos.get("tipo_grafico")
    if tipo == "mapa":
        # Nivel real de la pieza (corrección 2/3 G4 p.6/18):
        # conclusión, leyenda y tabla agregan los territorios
        # al nivel que dice la pieza, como la app.
        grupos_mapa = _grupos_mapa(pieza, datos)
        if grupos_mapa:
            _nivel, singular, filas_mapa, _no_rec = grupos_mapa
            con_valor = [(valor, {"x": nombre_grupo})
                         for nombre_grupo, valor in filas_mapa
                         if valor is not None]
            if con_valor:
                mayor_mapa = max(y for y, _ in con_valor)
                menor_mapa = min(y for y, _ in con_valor)
                # Nivel real con género y número (corrección 5
                # F8 G4 p.6/18), igual que el resumen de la app.
                articulo = ("el único" if singular == "municipio"
                            else "la única")
                plural = {"comunidad": "comunidades",
                          "provincia": "provincias",
                          "municipio": "municipios"}[singular]
                todas_palabra = (
                    "Todos los municipios" if singular == "municipio"
                    else f"Todas las {plural}")
                cada = ("cada uno" if singular == "municipio"
                        else "cada una")
                if len(con_valor) == 1:
                    return (
                        f"{con_valor[0][1]['x']} "
                        f"({cifra(mayor_mapa)}) es {articulo} "
                        f"{singular} con datos.")
                if mayor_mapa == menor_mapa:
                    todas = lista([nombre(p) for _, p in con_valor])
                    return (f"{todas_palabra} empatan: {todas} "
                            f"({cifra(mayor_mapa)} {cada}).")
                return (
                    f"{extremo(con_valor, mayor_mapa, 'mayor', cada)}, "
                    f"{extremo(con_valor, menor_mapa, 'menor', cada)}, "
                    f"entre {len(con_valor)} "
                    f"{singular if len(con_valor) == 1 else plural}.")
    if tipo == "dispersion":
        pares = []
        for y, punto in puntos:
            try:
                pares.append((float(punto.get("x")), y))
            except (TypeError, ValueError):
                continue
        if not pares:
            return "Sin puntos que resumir en el periodo que miras."
        columna_x = str(datos.get("columna_x") or "la primera cifra")
        columna_y = str(datos.get("columna_y") or "la segunda cifra")
        # Corrección 7 F8 G4 p.18: rangos y medias reales del
        # recorte (extras.dispersion), espejo de la app; sin
        # extras se ordena solo por x estable como la app
        # (ordenar tuplas cambiaba las mitades y las medias).
        real = (datos.get("extras") or {}).get("dispersion")
        xs = [x for x, _ in pares]
        ys = [y for _, y in pares]
        ensenados = int(real["ensenados"]) if real else len(pares)
        x_min = float(real["x_min"]) if real else min(xs)
        x_max = float(real["x_max"]) if real else max(xs)
        y_min = float(real["y_min"]) if real else min(ys)
        y_max = float(real["y_max"]) if real else max(ys)
        muestra_txt = (
            f" de muestra repartida de {_numero(real['filas'])} "
            "filas con las dos cifras"
            if real and real.get("muestra") else ", uno por fila")
        texto = (
            f"{_numero(ensenados)} "
            f"{'punto' if ensenados == 1 else 'puntos'}"
            f"{muestra_txt}: {columna_x} entre "
            f"{numero_sin_relleno(x_min)} y "
            f"{numero_sin_relleno(x_max)}, y {columna_y} entre "
            f"{cifra_dispersion(y_min)} y "
            f"{cifra_dispersion(y_max)}.")
        total_pares = int(real["filas"]) if real else len(pares)
        if total_pares >= 4 and x_max > x_min:
            if real:
                media_baja = real.get("media_baja")
                media_alta = real.get("media_alta")
                relacion = real.get("relacion")
            else:
                ordenados = sorted(pares, key=lambda par: par[0])
                mitad = len(ordenados) // 2
                baja = ordenados[:mitad]
                alta = ordenados[mitad:]
                media_baja = sum(y for _, y in baja) / len(baja)
                media_alta = sum(y for _, y in alta) / len(alta)
                rango = y_max - y_min
                relacion = (
                    ("mayor" if media_alta > media_baja else "menor")
                    if rango and abs(media_alta - media_baja)
                    > 0.1 * rango else None)
            if media_baja is not None and media_alta is not None:
                if relacion:
                    texto += (
                        f" Cuando {columna_x} es mayor, {columna_y} "
                        f"tiende a ser {relacion} (media "
                        f"{cifra_dispersion(media_alta)} frente a "
                        f"{cifra_dispersion(media_baja)} "
                        "en la mitad baja).")
                else:
                    texto += (
                        f" No se ve una relación clara entre "
                        f"{columna_x} y {columna_y} en estos puntos.")
        return texto
    if tipo == "linea":
        primero_y, primero = puntos[0]
        ultimo_y, ultimo = puntos[-1]
        direccion = ("Sube" if ultimo_y > primero_y else
                     "Baja" if ultimo_y < primero_y else
                     "Se mantiene")
        maximos = lista([nombre(p) for y, p in puntos
                         if y == mayor_y])
        minimos = lista([nombre(p) for y, p in puntos
                         if y == menor_y])
        return (
            f"{direccion} de {cifra(primero_y)} "
            f"({nombre(primero)}) a {cifra(ultimo_y)} "
            f"({nombre(ultimo)}); máximo {cifra(mayor_y)} en "
            f"{maximos} y mínimo {cifra(menor_y)} en "
            f"{minimos}.")
    if tipo == "anillo":
        total = sum(y for y, _ in puntos)
        pct = ""
        if total:
            pct = (" (" + _numero(100 * mayor_y / total, 1)
                   + " % del total"
                   + (" cada una)" if sum(
                       1 for y, _ in puntos if y == mayor_y) > 1
                      else ")"))
        lideres = [nombre(p) for y, p in puntos if y == mayor_y]
        if len(lideres) > 1:
            return (f"{lista(lideres)} empatan en cabeza: "
                    f"{cifra(mayor_y)} cada una{pct}.")
        return f"{lideres[0]} lidera: {cifra(mayor_y)}{pct}."
    nombradas = [(y, punto) for y, punto in puntos
                 if str(punto.get("x")) != "Otros"]
    otros = [(y, punto) for y, punto in puntos
             if str(punto.get("x")) == "Otros"]
    if otros and nombradas:
        if len(nombradas) == 1:
            y, punto = nombradas[0]
            return (f"{nombre(punto)} ({cifra(y)}) es la única "
                    f"categoría nombrada; «Otros» "
                    f"{cifra(otros[0][0])}.")
        mayor_n = max(y for y, _ in nombradas)
        menor_n = min(y for y, _ in nombradas)
        if mayor_n == menor_n:
            return (f"Todas las categorías nombradas empatan a "
                    f"{cifra(mayor_n)} entre {len(nombradas)}; "
                    f"«Otros» {cifra(otros[0][0])}.")
        return (
            f"{extremo(nombradas, mayor_n, 'mayor')}, "
            f"{extremo(nombradas, menor_n, 'menor')} "
            f"entre {len(nombradas)}; «Otros» "
            f"{cifra(otros[0][0])}.")
    if len(puntos) == 1:
        singular_visto = _nivel_visto_mapa(datos).get("nivel") \
            if tipo == "mapa" else None
        que = (
            f"{'el único' if singular_visto == 'municipio' else 'la única'} "
            f"{singular_visto} con datos"
            if singular_visto in ("comunidad", "provincia", "municipio")
            else "la única comunidad con datos" if tipo == "mapa"
            else "la única categoría con datos")
        return f"{nombre(puntos[0][1])} ({cifra(mayor_y)}) es {que}."
    categorias = {str(punto.get("x"))
                  for punto in datos.get("puntos") or []}
    if mayor_y == menor_y:
        todas = lista([nombre(p) for _, p in puntos])
        cola = (f" en {len(categorias)} categorías."
                if tipo != "mapa" and len(categorias) > 1 else ".")
        return (f"Todas empatan: {todas} "
                f"({cifra(mayor_y)} cada una)" + cola)
    if tipo == "mapa":
        return (f"{extremo(puntos, mayor_y, 'mayor')}, "
                f"{extremo(puntos, menor_y, 'menor')}.")
    cola = (f" en {len(categorias)} categorías."
            if len(categorias) > 1 else ".")
    return (f"{extremo(puntos, mayor_y, 'mayor')}, "
            f"{extremo(puntos, menor_y, 'menor')}" + cola)


def _pieza_html(foto: dict, pieza: dict,
                imagenes: dict[str, bytes],
                descartadas: set[str]) -> str:
    datos = pieza.get("datos") or {}
    tipo = pieza.get("tipo")
    titulo = _titulo_pieza(pieza)
    clases = ["pieza"]
    # F8 G4: la pieza es H2 tras el H1 del documento; antes era
    # H3 y la jerarquía saltaba un nivel (1.3.1/2.4.6).
    cuerpo: list[str] = [f"<h2>{_e(titulo)}</h2>"]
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
        conclusion = _conclusion_grafico(pieza, datos)
        incrustada = _imagen_incrustada(imagenes.get(pieza["id"]))
        if incrustada:
            # F8 G4: el alt lleva la conclusión, no «Gráfico
            # «título»» a secas; y la conclusión va también como
            # texto visible bajo la imagen, como en el lienzo.
            cuerpo.append(
                f'<img class="grafico" src="{incrustada}" '
                f'alt="Gráfico «{_e(titulo)}». {_e(conclusion)}">')
        cuerpo.append(_parrafos(conclusion))
        resumen = (datos.get("extras") or {}).get("resumen_corto") \
            or datos.get("resumen")
        if resumen and resumen.strip() != conclusion:
            cuerpo.append(_parrafos(resumen, "suave"))
        # Durante un cruce, el resumen declara qué reparto
        # describe. En el archivo el cruce filtra también a su
        # pieza origen (G5 T11); solo una pieza manual/de banco,
        # que no se recalcula, sale completa y se declara.
        cruce = ((foto.get("contexto") or {}).get("interaccion")
                 or {}).get("cruce")
        if cruce:
            que_cruce = (
                "«" + str(cruce.get("columna") or "").replace(
                    "_", " ") + " = "
                + str(cruce.get("etiqueta")
                      or cruce.get("valor")) + "»")
            es_manual_completo = (
                "receta" in pieza
                and not (pieza.get("receta") or {}).get("rol")
                and datos.get("tipo_grafico") != "mapa")
            cuerpo.append(_parrafos(
                "Este reparto es el completo, sin aplicar el "
                "cruce puesto (" + que_cruce + "): es una pieza "
                "manual o de banco y el recorte no la recorta."
                if es_manual_completo else
                "Este reparto ya va filtrado por el cruce puesto ("
                + que_cruce + ").", "suave"))
        grupos_mapa = (_grupos_mapa(pieza, datos)
                       if datos.get("tipo_grafico") == "mapa"
                       else None)
        if grupos_mapa:
            nivel_mapa, _singular, filas_mapa, no_rec = grupos_mapa
            medida_mapa = datos.get("columna_y") or "Valor"
            visto_mapa = _nivel_visto_mapa(datos)
            ambito_mapa = (
                f" de {visto_mapa['comunidad_nombre']}"
                if nivel_mapa == "Provincia"
                and visto_mapa.get("comunidad_nombre")
                else f" de {visto_mapa['provincia_nombre']}"
                if nivel_mapa == "Municipio"
                and visto_mapa.get("provincia_nombre") else "")
            cuerpo.append(_tabla_html(
                [nivel_mapa, medida_mapa],
                [{nivel_mapa: nombre, medida_mapa: valor}
                 for nombre, valor in filas_mapa + no_rec],
                titulo="Leyenda con valores exactos por "
                       + {"Comunidad": "comunidades",
                          "Provincia": "provincias",
                          "Municipio": "municipios"}[nivel_mapa]
                       + ambito_mapa
                       + ", al nivel que se miraba al exportar"))
        elif (tabla := datos.get("tabla_exacta") or {}) and \
                (columnas := [c.get("nombre")
                              for c in tabla.get("columnas") or []]) \
                and tabla.get("filas"):
            combinaciones = (datos.get("extras") or {}).get(
                "combinaciones") or {}
            dispersion = (datos.get("extras") or {}).get(
                "dispersion") or {}
            # Corrección 7 F8 G4 p.18: la leyenda de dispersión
            # trae los puntos enseñados y declara la muestra con
            # las filas reales, como la tabla exacta de la app.
            if dispersion.get("muestra"):
                titulo_leyenda = (
                    "Leyenda con valores exactos: muestra "
                    "repartida de "
                    f"{_numero(dispersion['ensenados'])} de "
                    f"{_numero(dispersion['filas'])} filas con las "
                    "dos cifras; rangos, medias y sumas por valor "
                    f"miran las {_numero(dispersion['filas'])} "
                    "filas enteras del recorte")
            # La foto acota listas: si la leyenda trae menos
            # filas que combinaciones reales, el corte se
            # declara con el total verdadero, venga del corte
            # de tabla o del acotado de la foto.
            elif combinaciones.get("total") and \
                    len(tabla["filas"]) < combinaciones["total"]:
                titulo_leyenda = (
                    "Leyenda con valores exactos: se enseñan las "
                    f"primeras {_numero(len(tabla['filas']))} "
                    f"de {_numero(combinaciones['total'])} "
                    "combinaciones; el resto se ve exportando los "
                    "datos del detalle filtrado desde «Exportar» "
                    "en la aplicación")
            elif combinaciones.get("ensenadas", 0) < \
                    combinaciones.get("total", 0):
                titulo_leyenda = (
                    "Leyenda con valores exactos: todas las "
                    f"{_numero(combinaciones['total'])} "
                    "combinaciones; el gráfico enseña "
                    f"{_numero(combinaciones['ensenadas'])} de "
                    f"{_numero(combinaciones['total'])}")
            else:
                titulo_leyenda = "Leyenda con valores exactos"
            cuerpo.append(_tabla_html(
                columnas, tabla["filas"],
                titulo=titulo_leyenda))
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
                    "agrupa una columna personal oculta o en pantalla "
                    "enseña el reparto completo sin el cruce "
                    "puesto); van sus cifras exactas en la leyenda.", "suave"))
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
        if detalle.get("completo") is False:
            partes.append(
                f'<p class="negrita">Suma de {_e(medida)} sobre la '
                f'muestra filtrada guardada: {_e(suma)}. No es la '
                'suma del recorte entero.</p>')
        else:
            partes.append(
                f'<p class="negrita">Suma de {_e(medida)} sobre '
                f'todas las filas filtradas: {_e(suma)}.</p>')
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
