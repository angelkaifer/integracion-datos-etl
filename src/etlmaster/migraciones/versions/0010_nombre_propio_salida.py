"""Nombre propio de la salida: distinguir renombrada de «Salida N» (0.10.40).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def _columnas(tabla: str) -> set[str]:
    """Nombres de columna actuales de una tabla.

    Args:
        tabla: nombre de la tabla.

    Returns:
        Conjunto de nombres de columna.
    """
    inspector = sa.inspect(op.get_bind())
    return {columna["name"] for columna in inspector.get_columns(tabla)}


def upgrade() -> None:
    """Añade ``nombre_propio`` a nodos y salidas, con su valor deducido.

    Compatible: lo existente llamado «Salida N» sin renombrar queda como
    nombre por defecto (0) y pasará a presentarse con el nombre de su
    origen; cualquier otro nombre se entiende puesto por la persona (1)
    y se respeta tal cual. Idempotente en bases creadas ya con la columna.
    """
    for tabla in ("nodos", "salidas"):
        if "nombre_propio" not in _columnas(tabla):
            op.add_column(
                tabla,
                sa.Column(
                    "nombre_propio",
                    sa.Integer(),
                    nullable=False,
                    server_default="0",
                ),
            )
        # «Salida» + espacio + solo dígitos = por defecto; el resto, propio.
        # Sin expresiones regulares (SQLite no las trae): se recorta el
        # prefijo y se comprueba que lo que queda son solo dígitos.
        op.execute(
            sa.text(
                f"UPDATE {tabla} SET nombre_propio = CASE "
                "WHEN nombre LIKE 'Salida %' "
                "AND TRIM(SUBSTR(nombre, 8)) <> '' "
                "AND TRIM(SUBSTR(nombre, 8)) NOT GLOB '*[^0-9]*' "
                "THEN 0 ELSE 1 END"
            )
            if op.get_bind().dialect.name == "sqlite"
            else sa.text(
                f"UPDATE {tabla} SET nombre_propio = CASE "
                "WHEN nombre ~ '^Salida [0-9]+$' THEN 0 ELSE 1 END"
            )
        )


def downgrade() -> None:
    """Retira la marca: los nombres guardados quedan como estaban."""
    for tabla in ("nodos", "salidas"):
        if "nombre_propio" in _columnas(tabla):
            op.drop_column(tabla, "nombre_propio")
