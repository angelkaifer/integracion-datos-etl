"""Resumen diario y silencio de avisos (F6 Grupo 5, D8 A).

El silencio es preferencia del proyecto (editor y centro leen la
misma verdad): ``dashboard_preferencias_aviso`` guarda las horas
elegidas o el «sin silencio» expreso; sin fila manda la propuesta
de la muestra A (22:00-08:00). El resumen de lo menor es uno por
proyecto y día de composición en Europe/Madrid, con unicidad en la
propia base como la foto de cierre: entrar diez veces no crea diez
resúmenes y el guardado se relee tal cual en el histórico (G6).
Borrar el proyecto se lleva preferencia y resúmenes en cascada.
Compatible e idempotente: si las tablas ya existen, no se tocan.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea preferencia de silencio y resúmenes si aún no existen."""
    conexion = op.get_bind()
    tablas = set(sa.inspect(conexion).get_table_names())
    if "dashboard_preferencias_aviso" not in tablas:
        op.create_table(
            "dashboard_preferencias_aviso",
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("silencio_json", sa.Text(), nullable=True),
            sa.Column("actualizada_en", sa.String(), nullable=False),
        )
    if "dashboard_resumenes_aviso" not in tablas:
        op.create_table(
            "dashboard_resumenes_aviso",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("dia", sa.String(), nullable=False),
            sa.Column("tramo_desde", sa.String(), nullable=True),
            sa.Column("tramo_hasta", sa.String(), nullable=False),
            sa.Column("compuesto_en", sa.String(), nullable=False),
            sa.Column("visto_en", sa.String(), nullable=True),
            sa.Column(
                "contenido_json", sa.Text(), nullable=False,
                server_default="{}"),
            sa.Column(
                "version_esquema", sa.Integer(), nullable=False,
                server_default="1"),
        )
        op.create_index(
            "ix_dashboard_resumenes_aviso_proyecto_id",
            "dashboard_resumenes_aviso",
            ["proyecto_id"],
        )
        op.create_index(
            "uq_dashboard_resumen_aviso_dia",
            "dashboard_resumenes_aviso",
            ["proyecto_id", "dia"],
            unique=True,
        )


def downgrade() -> None:
    """Retira resúmenes y preferencia; reglas y episodios quedan."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_resumenes_aviso" in tablas:
        op.drop_table("dashboard_resumenes_aviso")
    if "dashboard_preferencias_aviso" in tablas:
        op.drop_table("dashboard_preferencias_aviso")
