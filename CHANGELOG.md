# Registro de cambios

Todos los cambios relevantes de ETLMaster se anotan en este archivo.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y las versiones siguen [versionado semántico](https://semver.org/lang/es/).

## [0.1.0] - 2026-12-11

Primera versión usable. La aplicación arranca vacía; los datos de ejemplo de
`src/etlmaster/examples/` se suben a mano.

### Añadido

- Proyectos locales: crear, abrir y eliminar, cada uno con sus fuentes,
  su lienzo, sus salidas y sus informes.
- Etapa de llegada: subida de archivos CSV, JSON y Excel (`.xlsx`) en bruto,
  sin limpiar ni reescribir ningún valor. Detección de tipos por columna y
  aviso resumen de los valores que no encajan con su tipo.
- Rechazo de fuentes duplicadas por nombre o por contenido dentro del mismo
  proyecto, con mensaje en lenguaje llano.
- Historial de cargas por fuente: volver a cargar una versión nueva no borra
  la anterior, y recargar el archivo idéntico a la última carga se rechaza.
- Etapa de trabajo: lienzo libre de nodos con conexiones de salida correcta
  y de error. Catálogo de acciones de limpieza (recortar espacios,
  mayúsculas y minúsculas, quitar duplicados, quitar filas vacías o con
  errores, cambiar tipo, rellenar vacíos), uniones (unir tablas, apilar,
  buscar en otra, mapear) y operaciones (seleccionar y renombrar columnas,
  calculadora, agrupar y resumir, ordenar, duplicar tabla, añadir id, añadir
  número de fila, tomar muestra). Vista previa por nodo con filas buenas,
  filas con errores y avisos.
- Etapa de salida: tablas resultado con esquema guardado (columnas y tipos),
  buscador, contador de filas y descarga en CSV, Excel y JSON.
- Etapa de informes: dashboard con elementos por defecto del proyecto e
  informes propios agrupando por uno o dos campos (contar filas o sumar un
  campo), calculados al momento y con copia congelada al exportar a CSV o
  Excel.
- Persistencia en SQLite por defecto y PostgreSQL opcional, con el flujo
  guardado en tablas normalizadas de nodos y conexiones.
- Arranque con Docker (`docker compose up --build`), con `iniciar.bat` en
  Windows o `iniciar.sh` en Linux y macOS, y con el comando `etlmaster`.
  Puerto 8103 y configuración por variables de entorno `ETLMASTER_*`.
- Datos de ejemplo para probar a mano: `clientes.csv`, `ventas_sucias.csv`,
  `pedidos.json`, `pedidos_nuevos.csv` y `ventas_grandes.csv`.

### Todavía no incluido

- Fuentes desde base de datos, API web, dirección web o Google Sheets.
- Exportación del resultado a una base de datos.
- R en tiempo de ejecución y programación automática.
