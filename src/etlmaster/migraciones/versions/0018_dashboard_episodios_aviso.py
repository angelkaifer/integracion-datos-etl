"""Episodios y comprobaciones de aviso (F6 Grupo 2, D3/D4).

Un aviso por problema: ``dashboard_episodios_aviso`` guarda el
episodio abierto, actualizado o resuelto de cada regla, con
unicidad de abierto por regla y clave en la propia base (índice
parcial, patrón foto de cierre) para que reevaluar lo mismo no cree
gemelos. ``dashboard_comprobaciones_aviso`` fecha la última
comprobación de cada regla («mirado, no pasa» o motivo de no
evaluación) sin crear episodio por mirar. Borrar la regla o el
proyecto se lleva episodios y comprobaciones en cascada. Compatible
e idempotente: si las tablas ya existen, no se tocan.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea episodios y comprobaciones de aviso si aún no existen."""
    conexion = op.get_bind()
    tablas = set(sa.inspect(conexion).get_table_names())
    if "dashboard_episodios_aviso" not in tablas:
        op.create_table(
            "dashboard_episodios_aviso",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "regla_id",
                sa.String(),
                sa.ForeignKey(
                    "dashboard_reglas_aviso.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("clave", sa.String(), nullable=False),
            sa.Column("tipo", sa.String(), nullable=False),
            sa.Column(
                "estado", sa.String(), nullable=False,
                server_default="abierto"),
            sa.Column(
                "nivel", sa.String(), nullable=False,
                server_default="ambar"),
            sa.Column(
                "urgencia", sa.String(), nullable=False,
                server_default="menor"),
            sa.Column("cifra", sa.Float(), nullable=True),
            sa.Column("umbral", sa.Float(), nullable=True),
            sa.Column("desde_clave", sa.String(), nullable=True),
            sa.Column("desde_etiqueta", sa.String(), nullable=True),
            sa.Column("periodo_clave", sa.String(), nullable=True),
            sa.Column("periodo_etiqueta", sa.String(), nullable=True),
            sa.Column("abierta_en", sa.String(), nullable=False),
            sa.Column("ultima_comprobacion_en", sa.String(), nullable=False),
            sa.Column("resuelta_en", sa.String(), nullable=True),
            sa.Column("cifra_resolucion", sa.Float(), nullable=True),
            sa.Column(
                "anterior_id",
                sa.String(),
                sa.ForeignKey(
                    "dashboard_episodios_aviso.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "detalle_json", sa.Text(), nullable=False,
                server_default="{}"),
            sa.Column(
                "version_esquema", sa.Integer(), nullable=False,
                server_default="1"),
            sa.Column("orden", sa.Integer(), nullable=False),
        )
        op.create_index(
            "ix_dashboard_episodios_aviso_proyecto_id",
            "dashboard_episodios_aviso",
            ["proyecto_id"],
        )
        op.create_index(
            "ix_dashboard_episodios_aviso_regla_id",
            "dashboard_episodios_aviso",
            ["regla_id"],
        )
        op.create_index(
            "uq_dashboard_episodio_abierto",
            "dashboard_episodios_aviso",
            ["regla_id", "clave"],
            unique=True,
            sqlite_where=sa.text("estado = 'abierto'"),
            postgresql_where=sa.text("estado = 'abierto'"),
        )
    if "dashboard_comprobaciones_aviso" not in tablas:
        op.create_table(
            "dashboard_comprobaciones_aviso",
            sa.Column(
                "regla_id",
                sa.String(),
                sa.ForeignKey(
                    "dashboard_reglas_aviso.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("comprobada_en", sa.String(), nullable=False),
            sa.Column("resultado", sa.String(), nullable=False),
            sa.Column(
                "motivo", sa.Text(), nullable=False, server_default=""),
            sa.Column(
                "detalle_json", sa.Text(), nullable=False,
                server_default="{}"),
        )
        op.create_index(
            "ix_dashboard_comprobaciones_aviso_proyecto_id",
            "dashboard_comprobaciones_aviso",
            ["proyecto_id"],
        )


def downgrade() -> None:
    """Retira episodios y comprobaciones; las reglas quedan."""
    tablas = set(sa.inspect(op.get_bind()).get_table_names())
    if "dashboard_comprobaciones_aviso" in tablas:
        op.drop_table("dashboard_comprobaciones_aviso")
    if "dashboard_episodios_aviso" in tablas:
        op.drop_table("dashboard_episodios_aviso")
