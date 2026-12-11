"""Types et colonnes SQLAlchemy partagés entre plusieurs fichiers de modèles."""

from typing import Any

from sqlalchemy import Enum, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import mapped_column

from app.core.enums import Objective

# Une seule instance : le type ENUM PostgreSQL « objective » sert à campaigns et à briefs.
objective_enum = Enum(Objective, name="objective")


def fk(target: str, *, ondelete: str = "CASCADE", nullable: bool = False, **kwargs: Any):
    """Clé étrangère UUID indexée."""
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey(target, ondelete=ondelete, **kwargs),
        nullable=nullable,
        index=True,
    )
