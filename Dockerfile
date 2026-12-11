# ETLMaster 0.1 — imagen de la aplicación web local.
# Sin secretos en la imagen: la configuración llega por variables de entorno.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Solo lo necesario para instalar el paquete (código y metadatos).
COPY pyproject.toml README.md ./
COPY src ./src

# Instala el paquete y crea el usuario sin privilegios que ejecutará la app.
# /datos guarda la base de datos SQLite y pertenece a ese usuario, para que el
# volumen montado ahí sea escribible sin correr como root.
RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 app \
    && mkdir -p /datos \
    && chown app:app /datos

USER app

# Dentro del contenedor hay que escuchar en todas las interfaces para que el
# puerto publicado por Docker llegue a la app; fuera, el acceso sigue siendo
# el que decida quien publica el puerto (ver docker-compose.yml).
ENV ETLMASTER_HOST=0.0.0.0 \
    ETLMASTER_PUERTO=8103 \
    ETLMASTER_DATABASE_URL=sqlite:////datos/etlmaster.db

VOLUME ["/datos"]
EXPOSE 8103

CMD ["etlmaster"]
