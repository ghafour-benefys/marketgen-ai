"""Versions de contenu : accroche et champs propres à la plateforme.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-26 09:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "content_versions",
        sa.Column("hook", sa.Text(), server_default="", nullable=False),
    )
    # email_subject, email_preview, video_script
    op.add_column(
        "content_versions",
        sa.Column(
            "extras",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("content_versions", "extras")
    op.drop_column("content_versions", "hook")
