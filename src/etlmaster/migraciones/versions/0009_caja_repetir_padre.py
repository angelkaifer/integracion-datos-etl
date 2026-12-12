"""Caja «Repetir por cada…»: los pasos de dentro cuelgan de su caja.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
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
    """Añade ``nodos.padre_id``: vacío = lienzo principal.

    Sin migración de datos: todo lo existente queda en el lienzo
    principal, como estaba. Idempotente en bases creadas ya con la
    columna.
    """
    if "padre_id" in _columnas("nodos"):
        return
    # SQLite no admite añadir una FK con ALTER y el modo lote recrearía
    # nodos disparando el borrado en cascada de conexiones: allí la
    # columna va sin FK (la aplicación mantiene la pertenencia y borra
    # los hijos antes que su caja). En Postgres sí va con FK. Las bases
    # nuevas nacen con FK desde los metadatos.
    if op.get_bind().dialect.name == "postgresql":
        op.add_column(
            "nodos",
            sa.Column(
                "padre_id",
                sa.String(),
                sa.ForeignKey("nodos.id", ondelete="CASCADE"),
                nullable=True,
            ),
        )
    else:
        op.add_column("nodos", sa.Column("padre_id", sa.String(), nullable=True))
    op.create_index("ix_nodos_padre_id", "nodos", ["padre_id"])


def downgrade() -> None:
    """Retira la pertenencia a caja (los pasos de dentro se pierden)."""
    if "padre_id" not in _columnas("nodos"):
        return
    op.drop_index("ix_nodos_padre_id", table_name="nodos")
    op.drop_column("nodos", "padre_id")
