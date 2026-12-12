"""Banco de construcción de resultados: grafo de análisis propio (0.10.42).

Tablas nuevas ``analisis_piezas``, ``analisis_conexiones``,
``analisis_resultados`` y ``analisis_componentes``. No se toca el
grafo ETL (nodos/conexiones) ni los informes: el elemento R actual
convive tal cual. Compatible e idempotente: si una tabla ya existe
(base creada con el esquema nuevo), se deja como está.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def _tablas() -> set[str]:
    """Nombres de tabla actuales de la base."""
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    """Crea las tablas del banco si no existen, sin tocar lo demás."""
    existentes = _tablas()
    if "analisis_piezas" not in existentes:
        op.create_table(
            "analisis_piezas",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("tipo", sa.String(), nullable=False),
            sa.Column("nombre", sa.String(), nullable=False),
            sa.Column("parametros_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("x", sa.Float(), nullable=False, server_default="40"),
            sa.Column("y", sa.Float(), nullable=False, server_default="40"),
            sa.Column("orden", sa.Integer(), nullable=False),
        )
        op.create_index("ix_analisis_piezas_proyecto_id", "analisis_piezas", ["proyecto_id"])
    if "analisis_conexiones" not in existentes:
        op.create_table(
            "analisis_conexiones",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "origen_id",
                sa.String(),
                sa.ForeignKey("analisis_piezas.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "destino_id",
                sa.String(),
                sa.ForeignKey("analisis_piezas.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("puerto_origen", sa.String(), nullable=False, server_default="tabla"),
            sa.Column("puerto_destino", sa.String(), nullable=False, server_default="tabla"),
            sa.Column("orden", sa.Integer(), nullable=False),
        )
        op.create_index(
            "ix_analisis_conexiones_proyecto_id",
            "analisis_conexiones",
            ["proyecto_id"],
        )
    if "analisis_resultados" not in existentes:
        op.create_table(
            "analisis_resultados",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "pieza_id",
                sa.String(),
                sa.ForeignKey("analisis_piezas.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("huella", sa.String(), nullable=False),
            sa.Column("estado", sa.String(), nullable=False),
            sa.Column("datos_json", sa.Text(), nullable=False),
            sa.Column("creado_en", sa.String(), nullable=False),
            sa.Column("orden", sa.Integer(), nullable=False),
        )
        op.create_index(
            "ix_analisis_resultados_proyecto_id",
            "analisis_resultados",
            ["proyecto_id"],
        )
        op.create_index("ix_analisis_resultados_pieza_id", "analisis_resultados", ["pieza_id"])
        op.create_index("ix_analisis_resultados_huella", "analisis_resultados", ["huella"])
    if "analisis_componentes" not in existentes:
        op.create_table(
            "analisis_componentes",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "proyecto_id",
                sa.String(),
                sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("nombre", sa.String(), nullable=False),
            sa.Column("definicion_json", sa.Text(), nullable=False),
            sa.Column("creado_en", sa.String(), nullable=False),
            sa.Column("orden", sa.Integer(), nullable=False),
        )
        op.create_index(
            "ix_analisis_componentes_proyecto_id",
            "analisis_componentes",
            ["proyecto_id"],
        )


def downgrade() -> None:
    """Retira las tablas del banco; el resto queda como estaba."""
    existentes = _tablas()
    for tabla in (
        "analisis_componentes",
        "analisis_resultados",
        "analisis_conexiones",
        "analisis_piezas",
    ):
        if tabla in existentes:
            op.drop_table(tabla)
