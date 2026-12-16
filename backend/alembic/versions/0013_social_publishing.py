"""Comptes sociaux reliés et publications envoyées.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-16 21:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
NOW = sa.text("now()")
NEW_ID = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_table(
        "social_accounts",
        sa.Column("id", UUID, server_default=NEW_ID, nullable=False),
        sa.Column("brand_id", UUID, nullable=False),
        sa.Column("user_token", sa.Text(), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("page_id", sa.String(length=64), nullable=True),
        sa.Column("page_name", sa.String(length=255), nullable=True),
        sa.Column("page_token", sa.Text(), nullable=True),
        sa.Column("instagram_id", sa.String(length=64), nullable=True),
        sa.Column("instagram_username", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["brand_id"], ["brands.id"],
            name=op.f("fk_social_accounts_brand_id_brands"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_social_accounts")),
    )
    op.create_index(
        op.f("ix_social_accounts_brand_id"), "social_accounts", ["brand_id"], unique=True
    )
    op.create_table(
        "publications",
        sa.Column("id", UUID, server_default=NEW_ID, nullable=False),
        sa.Column("content_id", UUID, nullable=False),
        sa.Column("version_id", UUID, nullable=True),
        sa.Column("platform", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("external_id", sa.String(length=128), nullable=True),
        sa.Column("permalink", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["content_id"], ["contents.id"],
            name=op.f("fk_publications_content_id_contents"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"], ["content_versions.id"],
            name=op.f("fk_publications_version_id_content_versions"), ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_publications")),
    )
    op.create_index(op.f("ix_publications_content_id"), "publications", ["content_id"])
    op.create_index(op.f("ix_publications_version_id"), "publications", ["version_id"])


def downgrade() -> None:
    op.drop_table("publications")
    op.drop_table("social_accounts")
