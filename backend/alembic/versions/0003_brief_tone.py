"""Briefs : ton choisi pour la génération.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11 12:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("briefs", sa.Column("tone", sa.String(length=30), nullable=True))


def downgrade() -> None:
    op.drop_column("briefs", "tone")
