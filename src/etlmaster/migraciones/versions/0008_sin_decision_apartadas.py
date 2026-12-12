"""La salida lleva solo filas buenas: fuera la decisión por salida (0.9.3).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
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
    """Retira la decisión registrada sobre las filas que no encajan.

    Desde la 0.9.3 esas filas no pasan a la salida sí o sí, sin opción
    de incluirlas tal cual: la columna sobra. Una base 0.9.2 con salidas
    en «incluir» migra al arrancar conservando proyectos, salidas,
    resultados guardados y el registro de las filas que no pasaron; la
    salida pasa a ser el resultado guardado limpio. Idempotente: una
    base creada ya sin la columna no se toca.
    """
    if "decision_apartadas" not in _columnas("salidas"):
        return
    # DROP COLUMN nativo, sin modo lote: recrear la tabla salidas en
    # SQLite dispararía el borrado en cascada de los informes que
    # cuelgan de cada salida. SQLite moderno y Postgres lo admiten.
    op.drop_column("salidas", "decision_apartadas")


def downgrade() -> None:
    """Recrea la decisión registrada, sin inventar ninguna elección."""
    if "decision_apartadas" in _columnas("salidas"):
        return
    op.add_column(
        "salidas",
        sa.Column(
            "decision_apartadas",
            sa.String(),
            nullable=False,
            server_default="sin_decidir",
        ),
    )
