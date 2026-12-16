# Límites administrativos de España (asset del Dashboard)

Geometrías de comunidades/ciudades autónomas, provincias y municipios de
España para los mapas del Dashboard (ECharts), versionadas con el código:
sin CDN, sin red en tiempo de ejecución y sin descargar nada al usar la app.

## Atribución y licencia (obligatoria)

**Obra derivada de AU Unidades administrativas 2026 CC-BY 4.0 ign.es**

- Fuente oficial: Instituto Geográfico Nacional de España (IGN),
  colección «AU Unidades administrativas» de su API OGC de fenómenos:
  <https://api-features.ign.es/collections/administrativeunit>
- Licencia: CC BY 4.0 según la licencia de uso del IGN
  (Orden FOM/2807/2015):
  <https://www.ign.es/resources/licencia/Condiciones_licenciaUso_IGN.pdf>
  y <https://creativecommons.org/licenses/by/4.0/deed.es>
- La atribución anterior debe mostrarse visible junto al mapa
  (a pie de mapa, leyenda o créditos), tal como exige la licencia.
- Obra derivada: las geometrías originales se han simplificado y
  redondeado para su uso en pantalla (ver `manifiesto.json`). No son
  aptas para medición, catastro ni delimitación jurídica.

## Contenido y esquema exacto

| Fichero | Contenido |
|---|---|
| `indice.json` | Jerarquía y nombres (sin geometría) |
| `espana.geojson` | 19 comunidades/ciudades autónomas |
| `provincias.geojson` | 52 provincias (50 + Ceuta `51` + Melilla `52`) |
| `municipios/<provincia>.geojson` | Municipios de esa provincia, p. ej. `municipios/41.geojson` (Sevilla) |
| `manifiesto.json` | Fuente, licencia, fecha, proceso, conteos y huellas SHA-256 |

`indice.json` tiene exactamente estas claves:

```json
{
  "comunidades": [{"codigo": "01", "nombre": "Andalucía", "provincia_codigos": ["04", "11"]}],
  "provincias":  [{"codigo": "41", "nombre": "Sevilla", "comunidad_codigo": "01"}],
  "municipios":  [{"codigo": "41091", "nombre": "Sevilla", "provincia_codigo": "41", "comunidad_codigo": "01"}]
}
```

Códigos INE como texto, con ceros a la izquierda: comunidad 2 dígitos
(`01`–`19`, Ceuta `18`, Melilla `19`), provincia 2 dígitos (`01`–`52`),
municipio 5 dígitos (provincia + municipio). En total 19 comunidades,
52 provincias y 8.132 municipios. Los nombres son los literales del IGN
(`nameunit`); cuando la fuente da forma bilingüe viene unida con barra,
p. ej. `Araba/Álava`, `Cataluña/Catalunya` (no hay campo de alias aparte).

Cada GeoJSON es un `FeatureCollection` con geometrías `MultiPolygon` en
CRS84 (longitud, latitud; compatible con WGS84/ETRS89, Canarias incluida
en su posición real) y exactamente estas propiedades por feature:

```json
{"codigo": "41091", "nombre": "Sevilla", "padre_codigo": "41"}
```

`padre_codigo` es la comunidad en provincias, la provincia en municipios
y `"ES"` (España) en comunidades. El nivel país se descargó y validó
(1 feature, España), pero no se versiona como fichero propio: el mapa de
España es `espana.geojson` (comunidades).

Exclusiones de la fuente, documentadas en `manifiesto.json`: la
«comunidad» `20` y la «provincia» `54` de territorios no asociados, sus
81 comunidades/facerías con código `53xxx` (no son municipios INE) y los
7 `Territorio` sueltos (Isla del Perejil, Gibraltar, etc.).

## Cómo cargarlo (ECharts)

```js
// Nivel comunidad o provincia: un solo fichero.
const geojson = await (await fetch("/activos/geo-espana/espana.geojson")).json();
// const geojson = await (await fetch("/activos/geo-espana/provincias.geojson")).json();

// Nivel municipio: solo la provincia que se va a pintar.
const geojsonMun = await (await fetch("/activos/geo-espana/municipios/41.geojson")).json();

echarts.registerMap("es-comunidades", geojson);
option = { series: [{ type: "map", map: "es-comunidades", nameProperty: "codigo",
                      data: [{ name: "01", value: 123 }] }] }; // name = codigo INE
```

## Actualizar el asset

Descargar de nuevo de la colección oficial por nivel
(`items?nationallevelname=País|Comunidad autónoma|Provincia|Municipio`,
municipios paginados con `limit`/`offset`), simplificar con las
tolerancias de `manifiesto.json`, regenerar índice, README y manifiesto
con huellas nuevas, y validar conteos 19/52/8.132 antes de versionar.
