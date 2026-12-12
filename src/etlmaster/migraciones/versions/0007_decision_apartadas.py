"""Decisión por salida sobre las filas que no encajan (0.9.1).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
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
    """Añade la decisión registrada a cada salida existente.

    Las salidas que ya existían nacen «sin_decidir»: se sigue omitiendo
    como hasta ahora y el aviso con informe pedirá la elección la
    próxima vez que haya valores que no encajan. No se inventa ninguna
    decisión que el usuario no tomó. Idempotente: una base creada ya
    con la columna no se toca.
    """
    if "decision_apartadas" in _columnas("salidas"):
        return
    with op.batch_alter_table("salidas") as lote:
        lote.add_column(
            sa.Column(
                "decision_apartadas",
                sa.String(),
                nullable=False,
                server_default="sin_decidir",
            )
        )


def downgrade() -> None:
    """Quita la decisión registrada de las salidas."""
    if "decision_apartadas" not in _columnas("salidas"):
        return
    with op.batch_alter_table("salidas") as lote:
        lote.drop_column("decision_apartadas")
