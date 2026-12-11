"""Esquema inicial: el de la primera pincelada (0.1).

Diez tablas normalizadas: proyectos, fuentes, cargas con sus filas en
bruto, nodos y conexiones del lienzo, salidas con su esquema guardado,
informes con sus copias congeladas y actividad reciente. Las fuentes aún
no llevan origen/identidad/detalle: eso llega en la migración 0002, que
es la que sustituye a la antigua migración suave manual.

Revision ID: 0001
Revises:
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea las diez tablas del esquema inicial."""
    op.create_table(
        "proyectos",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("creado_en", sa.String(), nullable=False),
    )
    op.create_table(
        "fuentes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("tipo_archivo", sa.String(), nullable=False),
        sa.Column("huella_sha256", sa.String(), nullable=False),
        sa.Column("columnas_json", sa.Text(), nullable=False),
        sa.Column("creado_en", sa.String(), nullable=False),
    )
    op.create_index("ix_fuentes_proyecto_id", "fuentes", ["proyecto_id"])
    op.create_table(
        "cargas",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "fuente_id",
            sa.String(),
            sa.ForeignKey("fuentes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("num_filas", sa.Integer(), nullable=False),
        sa.Column("aviso_total", sa.Integer(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_cargas_fuente_id", "cargas", ["fuente_id"])
    op.create_table(
        "filas_cargadas",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "carga_id",
            sa.String(),
            sa.ForeignKey("cargas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("datos_json", sa.Text(), nullable=False),
    )
    op.create_index("ix_filas_cargadas_carga_id", "filas_cargadas", ["carga_id"])
    op.create_table(
        "nodos",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tipo", sa.String(), nullable=False),
        sa.Column("accion", sa.String(), nullable=True),
        sa.Column(
            "fuente_id",
            sa.String(),
            sa.ForeignKey("fuentes.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("parametros_json", sa.Text(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_nodos_proyecto_id", "nodos", ["proyecto_id"])
    op.create_index("ix_nodos_fuente_id", "nodos", ["fuente_id"])
    op.create_table(
        "conexiones",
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
            sa.ForeignKey("nodos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "destino_id",
            sa.String(),
            sa.ForeignKey("nodos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("salida", sa.String(), nullable=False),
        sa.Column("puerto", sa.Integer(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_conexiones_proyecto_id", "conexiones", ["proyecto_id"])
    op.create_table(
        "salidas",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nodo_id", sa.String(), nullable=False),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("esquema_json", sa.Text(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_salidas_proyecto_id", "salidas", ["proyecto_id"])
    op.create_index("ix_salidas_nodo_id", "salidas", ["nodo_id"])
    op.create_table(
        "informes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "salida_id",
            sa.String(),
            sa.ForeignKey("salidas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("agrupar_json", sa.Text(), nullable=False),
        sa.Column("medida", sa.String(), nullable=False),
        sa.Column("campo_medida", sa.String(), nullable=True),
        sa.Column("creado_en", sa.String(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_informes_proyecto_id", "informes", ["proyecto_id"])
    op.create_index("ix_informes_salida_id", "informes", ["salida_id"])
    op.create_table(
        "copias_informe",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "informe_id",
            sa.String(),
            sa.ForeignKey("informes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("destino", sa.String(), nullable=False),
        sa.Column("formato", sa.String(), nullable=False),
        sa.Column("datos_json", sa.Text(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_copias_informe_informe_id", "copias_informe", ["informe_id"])
    op.create_table(
        "actividad",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "proyecto_id",
            sa.String(),
            sa.ForeignKey("proyectos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fecha", sa.String(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
    )
    op.create_index("ix_actividad_proyecto_id", "actividad", ["proyecto_id"])


def downgrade() -> None:
    """Borra las diez tablas del esquema inicial."""
    for tabla in (
        "actividad",
        "copias_informe",
        "informes",
        "salidas",
        "conexiones",
        "nodos",
        "filas_cargadas",
        "cargas",
        "fuentes",
        "proyectos",
    ):
        op.drop_table(tabla)
