"""Migraciones versionadas del esquema con Alembic.

Viven dentro del paquete para viajar con la aplicación instalada. La app
las aplica al arrancar (ver ``persistencia``); también se pueden aplicar a
mano con ``etlmaster migrar`` o con la CLI de Alembic desde el repo
(``alembic upgrade head``).
"""
