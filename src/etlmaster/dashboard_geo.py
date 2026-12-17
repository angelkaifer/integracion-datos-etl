"""Mapa geográfico de España del Dashboard: códigos INE y jerarquía.

Los límites viven versionados en ``activos/geo-espana`` (fuente
oficial IGN, CC BY 4.0, con manifiesto de licencia y huellas). Este
módulo solo empareja valores de la salida con territorios por código
INE o nombre normalizado/alias; lo no reconocido se devuelve para
enseñarlo, nunca se pierde ni se coloca en un sitio falso.
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

_RUTA_GEO = Path(__file__).with_name("activos") / "geo-espana"

_ALIAS = {
    "bilbao": "bizkaia",
    "vizcaya": "bizkaia",
    "guipuzcoa": "gipuzkoa",
    "alava": "araba",
    "araba alava": "araba",
    "la coruna": "a coruna",
    "gerona": "girona",
    "lerida": "lleida",
    "orense": "ourense",
    "baleares": "illes balears",
    "islas baleares": "illes balears",
    "alacant": "alicante",
    "castello": "castellon",
    "valencia valencia": "valencia",
    "santa cruz": "santa cruz de tenerife",
    "las palmas de gran canaria": "las palmas",
    "ciudad autonoma de ceuta": "ceuta",
    "ciudad autonoma de melilla": "melilla",
    "comunidad de madrid": "madrid",
    "region de murcia": "murcia",
    "principado de asturias": "asturias",
    "comunidad foral de navarra": "navarra",
    "pais vasco": "euskadi",
    "castilla la mancha": "castilla la mancha",
    "castilla y leon": "castilla y leon",
}


def normalizar_geo(nombre: Any) -> str:
    texto = unicodedata.normalize("NFKD", str(nombre).casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-z0-9]+", " ", texto).strip()
    return _ALIAS.get(texto, texto)


@lru_cache(maxsize=1)
def indice_geo() -> dict[str, Any]:
    ruta = _RUTA_GEO / "indice.json"
    if not ruta.exists():
        return {"comunidades": [], "provincias": [], "municipios": []}
    return json.loads(ruta.read_text(encoding="utf-8"))


def nivel_columna_geo(nombre_columna: str, valores: list[str]) -> str:
    norm = normalizar_geo(nombre_columna).replace(" ", "_")
    if any(clave in norm for clave in ("comunidad", "region", "autonomia")):
        return "comunidad"
    if "provincia" in norm:
        return "provincia"
    if any(clave in norm for clave in ("municipio", "ciudad", "localidad", "poblacion")):
        return "municipio"
    if "pais" in norm:
        return "pais"
    # Sin pista en el nombre manda el emparejamiento: el nivel con
    # más valores reconocidos, de fino a grueso en empate.
    indice = indice_geo()
    mejor, mejor_cuenta = "provincia", -1
    for nivel, clave in (
        ("municipio", "municipios"),
        ("provincia", "provincias"),
        ("comunidad", "comunidades"),
    ):
        nombres = {normalizar_geo(t["nombre"]) for t in indice.get(clave) or []}
        codigos = {str(t["codigo"]) for t in indice.get(clave) or []}
        cuenta = sum(
            1 for v in valores if normalizar_geo(v) in nombres or str(v).strip() in codigos
        )
        if cuenta > mejor_cuenta:
            mejor, mejor_cuenta = nivel, cuenta
    return mejor


def emparejar_geo(nombre_columna: str, reparto: list[tuple],
                  agregacion: str = "suma") -> dict[str, Any]:
    """Territorios reconocidos y no reconocidos desde un reparto.

    ``reparto`` es [(valor original, cifra, filas)] ya agregado y
    filtrado. Al juntar valores en un territorio se agrega como
    manda la receta (grupo 5): la media pondera por filas y el
    mayor/menor no se suma; solo suma y conteo suman.
    """
    indice = indice_geo()
    valores = [entrada[0] for entrada in reparto]
    nivel = nivel_columna_geo(nombre_columna, valores)
    clave_indice = {
        "comunidad": "comunidades",
        "provincia": "provincias",
        "municipio": "municipios",
        "pais": "comunidades",
    }[nivel]
    territorios_indice = indice.get(clave_indice) or []
    por_nombre: dict[str, list[dict]] = {}
    por_codigo: dict[str, dict] = {}
    for territorio in territorios_indice:
        por_nombre.setdefault(normalizar_geo(territorio["nombre"]), []).append(territorio)
        # Nombres bilingües IGN con barra («País Vasco/Euskadi»,
        # «Araba/Álava»): cada forma empareja por separado.
        for parte in str(territorio["nombre"]).split("/"):
            por_nombre.setdefault(normalizar_geo(parte), []).append(territorio)
        por_codigo[str(territorio["codigo"])] = territorio
        for alias in territorio.get("alias") or []:
            por_nombre.setdefault(normalizar_geo(alias), []).append(territorio)
    provincias = {str(p["codigo"]): p for p in indice.get("provincias") or []}
    comunidades = {str(c["codigo"]): c for c in indice.get("comunidades") or []}
    reconocidos: dict[str, dict[str, Any]] = {}
    no_reconocidos: list[dict[str, Any]] = []
    for entrada_reparto in reparto:
        original, valor = entrada_reparto[0], entrada_reparto[1]
        cuantos = entrada_reparto[2] if len(entrada_reparto) > 2 else None
        texto = str(original).strip()
        candidatos: list[dict] = []
        if nivel == "pais":
            if normalizar_geo(texto) in ("espana", "es", "esp"):
                candidatos = [{"codigo": "ES", "nombre": "España"}]
        elif texto in por_codigo:
            candidatos = [por_codigo[texto]]
        elif texto.isdigit() and texto.zfill(2) in por_codigo and nivel != "municipio":
            candidatos = [por_codigo[texto.zfill(2)]]
        elif texto.isdigit() and texto.zfill(5) in por_codigo:
            candidatos = [por_codigo[texto.zfill(5)]]
        else:
            candidatos = por_nombre.get(normalizar_geo(texto), [])
        candidatos = list({str(c["codigo"]): c for c in candidatos}.values())
        if len(candidatos) != 1:
            # Ambiguo (municipio repetido) o desconocido: visible.
            no_reconocidos.append(
                {
                    "nombre": original,
                    "valor": valor,
                    "cuantos": cuantos,
                    "motivo": "ambiguo" if len(candidatos) > 1 else "no reconocido",
                }
            )
            continue
        territorio = candidatos[0]
        codigo = str(territorio["codigo"])
        provincia_codigo = territorio.get("provincia_codigo")
        comunidad_codigo = territorio.get("comunidad_codigo")
        if nivel == "provincia":
            provincia_codigo = codigo
            comunidad_codigo = (provincias.get(codigo) or {}).get("comunidad_codigo")
        elif nivel == "comunidad":
            comunidad_codigo = codigo
        entrada = reconocidos.setdefault(
            codigo,
            {
                "codigo": codigo,
                "nombre": territorio["nombre"],
                "valor": None,
                "provincia_codigo": provincia_codigo,
                "comunidad_codigo": comunidad_codigo,
                "comunidad_nombre": (comunidades.get(str(comunidad_codigo)) or {}).get("nombre"),
                "provincia_nombre": (provincias.get(str(provincia_codigo)) or {}).get("nombre"),
                "valores_originales": [],
                "cuantos": 0,
            },
        )
        if valor is not None:
            previo = entrada["valor"]
            if previo is None:
                entrada["valor"] = valor
            elif agregacion in ("media", "porcentaje"):
                peso_previo = entrada["cuantos"] or 0
                peso_nuevo = cuantos or 0
                entrada["valor"] = (
                    (previo * peso_previo + valor * peso_nuevo)
                    / (peso_previo + peso_nuevo)
                    if peso_previo + peso_nuevo else valor)
            elif agregacion == "maximo":
                entrada["valor"] = max(previo, valor)
            elif agregacion == "minimo":
                entrada["valor"] = min(previo, valor)
            else:
                entrada["valor"] = previo + valor
        entrada["cuantos"] = (entrada["cuantos"] or 0) + (cuantos or 0)
        entrada["valores_originales"].append(original)
    return {
        "agregacion": agregacion,
        "nivel_datos": nivel,
        "territorios": sorted(reconocidos.values(), key=lambda t: -(t["valor"] or 0.0)),
        "no_reconocidos": no_reconocidos,
        "fuente": "Obra derivada de AU Unidades administrativas 2026 CC-BY 4.0 ign.es",
    }
