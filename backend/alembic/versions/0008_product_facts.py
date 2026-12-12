"""Ingrédients et points de vente de la fiche produit (seules sources admises).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-12 09:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for name in ("ingredients", "sales_points"):
        op.add_column(
            "products",
            sa.Column(name, postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        )


def downgrade() -> None:
    op.drop_column("products", "sales_points")
    op.drop_column("products", "ingredients")
