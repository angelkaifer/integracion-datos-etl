# ETLMaster 0.2 — imagen de la aplicación web local.
# Sin secretos en la imagen: la configuración llega por variables de entorno.
FROM python:3.12-slim

# UTF-8 siempre: con locale POSIX, R contaba «sí» como 0 en silencio.
ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Solo lo necesario para instalar el paquete (código y metadatos).
COPY pyproject.toml README.md ./
COPY src ./src

# Controladores ODBC del sistema: unixODBC (pyodbc), el cliente de
# Firebird (firebird-driver), FreeTDS para SAP ASE y el controlador
# ODBC 18 de Microsoft para SQL Server. Access no tiene controlador
# en Linux: solo funciona en Windows con el lanzador local.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl gnupg unixodbc odbcinst libfbclient2 tdsodbc \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc \
        | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && chmod 644 /usr/share/keyrings/microsoft-prod.gpg \
    && curl -fsSL https://packages.microsoft.com/config/debian/12/prod.list \
        > /etc/apt/sources.list.d/microsoft-prod.list \
    && apt-get update && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

# Instala el paquete con todos los controladores de bases de datos y
# crea el usuario sin privilegios que ejecutará la app.
# /datos guarda la base de datos SQLite y pertenece a ese usuario, para que el
# volumen montado ahí sea escribible sin correr como root.
RUN pip install --no-cache-dir ".[todas-bd]" \
    && useradd --create-home --uid 10001 app \
    && mkdir -p /datos \
    && chown app:app /datos

USER app

# Dentro del contenedor hay que escuchar en todas las interfaces para que el
# puerto publicado por Docker llegue a la app; fuera, el acceso sigue siendo
# el que decida quien publica el puerto (ver docker-compose.yml).
# La app sabe que corre en contenedor: en Herramientas no promete
# instalar R en el Windows del usuario, porque desde aquí no puede.
ENV ETLMASTER_EN_CONTENEDOR=1 \
    ETLMASTER_HOST=0.0.0.0 \
    ETLMASTER_PUERTO=8103 \
    ETLMASTER_DATABASE_URL=sqlite:////datos/etlmaster.db

VOLUME ["/datos"]
EXPOSE 8103

CMD ["etlmaster"]
