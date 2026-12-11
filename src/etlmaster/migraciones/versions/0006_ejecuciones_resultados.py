"""Motor de ejecución: ejecuciones y almacén de resultados (rediseño fase 4).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea ejecuciones, resultados por paso y sus filas guardadas.

    Los proyectos existentes nacen «sin ejecutar todavía»: no se inventa
    ningún resultado para flujos que nunca se ejecutaron con el botón.
    """
    op.create_table(
        "ejecuciones",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("estado", sa.String(), nullable=False),
        sa.Column("iniciada_en", sa.String(), nullable=False),
        sa.Column("terminada_en", sa.String(), nullable=True),
        sa.Column("duracion_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("resumen_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("registro_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_ejecuciones_proyecto_id", "ejecuciones", ["proyecto_id"])
    op.create_table(
        "resultados_paso",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ejecucion_id",
            sa.String(),
            sa.ForeignKey("ejecuciones.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nodo_id", sa.String(), nullable=False),
        sa.Column("salida_id", sa.String(), nullable=True),
        sa.Column("huella", sa.String(), nullable=False),
        sa.Column("componentes_json", sa.Text(), nullable=False),
        sa.Column("estado", sa.String(), nullable=False),
        sa.Column("columnas_json", sa.Text(), nullable=False),
        sa.Column("filas_entrada", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("filas_salida", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_filas_error", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errores_previos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("descartadas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avisos_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("completo", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("bytes_guardados", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duracion_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reutilizado", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("creado_en", sa.String(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_resultados_paso_proyecto_id", "resultados_paso", ["proyecto_id"])
    op.create_index("ix_resultados_paso_ejecucion_id", "resultados_paso", ["ejecucion_id"])
    op.create_index("ix_resultados_paso_nodo_id", "resultados_paso", ["nodo_id"])
    op.create_index("ix_resultados_paso_salida_id", "resultados_paso", ["salida_id"])
    op.create_index("ix_resultados_paso_huella", "resultados_paso", ["huella"])
    op.create_table(
        "filas_resultado",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "resultado_id",
            sa.String(),
            sa.ForeignKey("resultados_paso.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("clase", sa.String(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("datos_json", sa.Text(), nullable=False),
    )
    op.create_index("ix_filas_resultado_resultado_id", "filas_resultado", ["resultado_id"])


def downgrade() -> None:
    """Quita el almacén de resultados (se pierden ejecuciones y filas)."""
    op.drop_table("filas_resultado")
    op.drop_table("resultados_paso")
    op.drop_table("ejecuciones")
