"""Visuels des contenus.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-16 16:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "content_images",
        sa.Column(
            "id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("content_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("background", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["content_id"], ["contents.id"],
            name=op.f("fk_content_images_content_id_contents"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"], ["content_versions.id"],
            name=op.f("fk_content_images_version_id_content_versions"), ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_images")),
    )
    op.create_index(
        op.f("ix_content_images_content_id"), "content_images", ["content_id"], unique=True
    )
    op.create_index(
        op.f("ix_content_images_version_id"), "content_images", ["version_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_content_images_version_id"), table_name="content_images")
    op.drop_index(op.f("ix_content_images_content_id"), table_name="content_images")
    op.drop_table("content_images")
