# Cómo contribuir

Gracias por el interés en ETLMaster. Esto es lo mínimo para trabajar en el
proyecto sin romper sus reglas.

## Preparar el entorno

Necesitas Python 3.12 o posterior. El proyecto usa
[uv](https://docs.astral.sh/uv/) para el entorno y las dependencias:

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
```

Para arrancar la aplicación en local: `uv run etlmaster` y abre
<http://127.0.0.1:8103/>. La app arranca vacía; sube a mano los archivos de
`src/etlmaster/examples/` para probar.

## Reglas del proyecto

- **Capas separadas.** El dominio no importa FastAPI ni SQLAlchemy; la
  aplicación orquesta los casos de uso; la infraestructura implementa los
  puertos; el transporte (API e interfaz) es fino. Un cambio que mezcle capas
  se pedirá rehacer.
- **Validación en un solo sitio.** Las comprobaciones viven en
  `validaciones.py` y devuelven el valor ya validado; las propiedades delegan
  ahí. No repitas la misma validación en cada clase.
- **Datos en bruto.** La llegada nunca limpia ni reescribe valores: carga tal
  cual y avisa. La limpieza ocurre en el lienzo, por decisión del usuario.
  Ningún cambio puede introducir limpieza silenciosa al cargar.
- **Textos en español llano**, de tú, con verbo y objeto en los botones. Los
  errores de negocio se explican en lenguaje llano, sin jerga técnica.
- **Nada específico de un cliente en el código.** Lo configurable va como
  datos o variables de entorno (`ETLMASTER_*`), nunca como constantes.
- **Secretos fuera del código.** Solo variables de entorno y `.env` sin
  versionar. Nunca contraseñas en código, documentación de ejemplo marcada
  como tal aparte, ni en mensajes de commit.
- **Pruebas con cada cambio.** Comportamiento nuevo o corregido lleva su
  prueba; la suite completa y Ruff deben quedar en verde.
- **Sin atribuciones ajenas.** El autor del proyecto es Angel Kaifer Guzman;
  los commits y documentos no llevan coautorías ni menciones a herramientas.

## Cambios y versiones

- Trabaja en una rama por cambio y describe en el mensaje de commit qué cambia
  y por qué, en presente y en español o inglés, pero con consistencia.
- Si el cambio afecta a lo que ve el usuario, añade una entrada en
  `CHANGELOG.md` bajo la versión en curso.
- La evolución es por migración y compatibilidad, sin reescrituras: si un
  cambio toca el modelo de datos, documenta cómo quedan los datos existentes.

## Licencia de las contribuciones

Al contribuir aceptas que tu aportación se publique bajo la misma licencia del
proyecto, EUPL-1.2 (ver `LICENSE`).
