"""Connexion directe avec un compte Instagram (sans Page Facebook).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-16 23:30:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("social_accounts", "user_token", existing_type=sa.Text(), nullable=True)
    op.add_column("social_accounts", sa.Column("ig_user_id", sa.String(length=64), nullable=True))
    op.add_column(
        "social_accounts", sa.Column("ig_username", sa.String(length=255), nullable=True)
    )
    op.add_column("social_accounts", sa.Column("ig_token", sa.Text(), nullable=True))
    op.add_column(
        "social_accounts",
        sa.Column("ig_token_expires_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("social_accounts", "ig_token_expires_at")
    op.drop_column("social_accounts", "ig_token")
    op.drop_column("social_accounts", "ig_username")
    op.drop_column("social_accounts", "ig_user_id")
    op.execute("DELETE FROM social_accounts WHERE user_token IS NULL")
    op.alter_column("social_accounts", "user_token", existing_type=sa.Text(), nullable=False)
