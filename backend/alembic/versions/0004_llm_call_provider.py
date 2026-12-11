"""Journal des appels LLM : fournisseur qui a répondu.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11 15:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("llm_calls", sa.Column("provider", sa.String(length=30), nullable=True))


def downgrade() -> None:
    op.drop_column("llm_calls", "provider")
