# Estado y hoja de ruta de ETLMaster

Estado a **0.10.25** (2026-12-12). Este documento dice qué hay de verdad,
qué está probado, qué falta y qué decisiones esperan. No promete fechas.

## Qué es hoy

Herramienta web local, en español llano, para traer datos tal cual vienen,
trabajarlos en un lienzo visual, exportar el resultado y generar informes.
Arranca vacía: nada precargado. Flujo en cinco pestañas: **1 Proyectos →
2 Llegada → 3 Trabajo → 4 Salida → 5 Informes**.

- **Llegada en bruto.** Todas las filas tal cual; la detección de tipos solo
  avisa. Se corrige en el lienzo, nunca al cargar.
- **Trabajo.** Lienzo libre con **46 pasos** (Limpiar, Unir tablas y
  Operaciones), muestra etiquetada para preparar y ejecución explícita
  completa. Incluye, entre otros: rescate de filas apartadas al cambiar el
  tipo, conciliar por grupo con signo y cobro agrupado/parcial, unión por
  condiciones, apilar hasta 12 tablas, filas sin pareja y combinaciones
  esperadas, comprobar calidad con motivo (NIF/NIE/CIF, IBAN, correo,
  teléfono, código postal), buscar parecidos sin asignar lo ambiguo,
  histórico de cambios, valor vigente en la fecha, detectar solapes,
  repartir un total exacto al céntimo, acumulado/media móvil y
  quedarse con la última (o primera) fila de cada grupo con empates
  conservados por defecto, comparar dos cantidades con tolerancia de
  redondeo sin esconder la diferencia y convertir unidades (masa,
  volumen, longitud, superficie, energía y tiempo, con unidad por fila
  o factor propio declarado) y vencimientos y caducidades con días restantes, estado y orden por urgencia (lista, sin enviar alertas).
- **Filas que no pasan.** Rechazo sí o sí, sin cálculo parcial: aviso
  pequeño de 10 segundos con Deshacer/Omitir como única mención; después,
  sin rastro en Salida, Informes, PDF ni copias.
- **Salida.** Esquema guardado, varias acciones a la vez, descarga en los
  formatos de abajo y exportación a base de datos con previa por números,
  todo o nada, sin borrar en destino. «Guardar foto de estos datos»
  congela el resultado con nombre y fecha de cierre como fuente inmutable
  reutilizable en el lienzo (apilar, cruzar, histórico), con comparación
  frente a la foto anterior de la misma salida.
- **Informes.** Dashboard dinámico con «Tus informes» primero; copia
  congelada al exportar a archivo (incluido PDF) o base de datos. Medidas:
  contar, sumar, media, mínimo, máximo, distintos, primero, último,
  mediana, percentiles 25/75/90, media ponderada y porcentaje (respecto a
  otra columna y % del total). El total general se recalcula, nunca es el
  promedio de los grupos.
- **Tipos.** Texto, entero, número, dinero, fecha, fecha con hora, hora,
  duración (horas:minutos, también más de 24 h), sí/no y porcentaje.

## Formatos

- **Entrada:** Excel (`.xlsx/.xls/.xlsm`, macros nunca ejecutadas), CSV,
  JSON/JSONL/NDJSON, ODS, texto delimitado y de ancho fijo, XML, YAML,
  HTML con tablas, Avro, BC3 de construcción, EIAC de seguros (XML),
  SEPA bancario (XML pain.001/pain.008/camt.053, también `.sepa`),
  SQLite arrastrado, ZIP y `.gz`; además base de datos, API web, dirección
  web de un archivo y Google Sheets.
- **Salida:** CSV, XLSX, ODS, JSON, JSONL, XML, TSV, YAML, HTML, SQLite,
  Avro y PDF de informes.
- **Parquet/Feather/ORC:** extra opcional `[parquet]` con pyarrow, fuera de
  la instalación base. Probado de verdad en 0.10.16 (ida y vuelta y
  subida/descarga en la app). Sin el extra, la app lo explica en llano.
- **BC3/EIAC/SEPA:** probados solo con archivos sintéticos fieles a la
  especificación pública. Pendiente la primera carga real para validar
  contra el programa/banco de origen. Límites declarados en el aviso de
  carga (en BC3, importe sin coeficientes; en EIAC no se valida el
  esquema, que no es público; en SEPA solo se lee, sin validar el
  esquema oficial ni enviar nada al banco, con totales de cabecera,
  lotes, resumen y saldos contrastados y descuadres avisados).
- DBF, estadísticos (`.sav/.dta/.sas7bdat`) y XLSB: solo si aparece demanda.

## Bases de datos: 7 de 10 probadas contra servidor real

Lectura en bruto y escritura creando tabla, insertando y actualizando por
clave, reverificadas el 2026-12-12: PostgreSQL 16, MySQL y MariaDB
(servidor MariaDB 11.8), Firebird 3.0, SQLite, SQL Server 2022 y Oracle
XE 21c. Tests en `tests/test_bd_reales.py`.

- **IBM Db2:** la imagen Community se descarga sin cuenta, pero no arranca
  en la máquina de desarrollo (sin namespaces de contenedor). Kit listo en
  `bd-pruebas/` para cerrarla en un PC con Docker.
- **Access:** el controlador del fabricante solo existe para Windows;
  pendiente probarlo allí con un `.accdb` real.
- **SAP ASE:** no hay servidor gratuito ni descarga sin registro; sin
  probar hasta que exista un servidor real.

## Seguridad y accesibilidad

Auditoría integral en 0.10.17 con correcciones: una URL pública no puede
redirigir a la red interna, la clave de API solo viaja por https, otra
página de localhost no puede cambiar nada, cabeceras completas (CSP
incluida), topes antes de parsear, entradas hostiles (XML/YAML/ZIP/BC3/
EIAC/Parquet muy anidados o desplegados) rechazadas en llano sin agotar la
memoria, secretos fuera de registro y exportación. Accesibilidad: teclado
completo con foco visible, tema oscuro, pantallas estrechas sin scroll
horizontal; NVDA queda por probar en Windows.

Escalado, sin decidir: autenticación si algún día se expone fuera de
`127.0.0.1` (hoy escucha solo en tu equipo), y firma/hash del instalador
de R y sus paquetes.

## Rendimiento

Con 100.500 pedidos y 7 pasos: ejecutar en unos 23 s y re-ejecutar sin
cambios en 0,10 s (0.9.8). Disco lleno siempre en llano, sin perder lo ya
guardado. Las uniones que explotarían paran contando parejas antes de
crearlas.

## Pendiente de probar en el PC de Angel

Nada de esto se puede comprobar en la máquina de desarrollo:

1. Windows: `iniciar.bat` y Docker.
2. R en Windows (detección e instalación guiada) y paquetes.
3. NVDA, ratón/teclado físicos y tacto móvil.
4. Google Sheets con la cuenta real.
5. Db2 con el kit `bd-pruebas/` y Access con un `.accdb` real.
6. Primera carga real BC3/EIAC/SEPA.

## Decisiones que esperan (puerta G2, sin implementar)

1. **Plantillas por sector en Proyectos:** A galería (recomendada),
   B catálogo en diálogo o C asistente «¿Qué quieres resolver?».
2. **Calendarios de dominio** (festivos por ámbito, periodo tarifario
   P1–P6, OEE, equivalencias entre ejercicios): genérico editable,
   precargados de dominio o híbrido por fases (recomendado).
3. **Sublienzo repetir-rama-por-valor:** repetir una rama por cada valor
   de una columna. Hoy cubierto en lo frecuente por conciliar por grupo
   y apilar con origen.
4. **Programación automática y 1.0:** el diseño de automatización va
   después de aprobar el flujo; R en tiempo de ejecución ya entra.
   La 1.0 llega cuando la versión se considere digna como producto;
   entonces se resetea el repositorio y empieza el desarrollo real,
   sin migrar datos viejos.

## Hoja de ruta

- **Hecho:** llegada completa, lienzo, salida, informes, accesibilidad,
  estadística Python/R, rediseño «Mesa de trabajo clara», formatos,
  filas apartadas sin rastro y los huecos de las simulaciones por sector
  (18 entornos, 244 procesos) hasta el menú de 46 pasos.
- **Siguiente, según decida Angel:** plantillas y calendarios (G2),
  sublienzo repetir-rama, diseño de programación automática.
- **Después:** candidata presentable y 1.0 en repositorio nuevo.
