"""Calendrier : date de publication effective.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-16 19:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "calendar_entries",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_calendar_entries_scheduled_at"), "calendar_entries", ["scheduled_at"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_calendar_entries_scheduled_at"), table_name="calendar_entries")
    op.drop_column("calendar_entries", "published_at")
