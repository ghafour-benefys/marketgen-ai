import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Enum, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, created_at_column, uuid_pk
from app.core.enums import Tone


def _brand_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("brands.id", ondelete="CASCADE"), index=True
    )


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    sector: Mapped[str] = mapped_column(String(120), default="", server_default="")
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    tone: Mapped[Tone] = mapped_column(Enum(Tone, name="tone"))
    languages: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    objectives: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    brand_guidelines: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    brand_brief: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = created_at_column()

    audiences: Mapped[list["Audience"]] = relationship(
        back_populates="brand", cascade="all, delete-orphan", passive_deletes=True
    )
    products: Mapped[list["Product"]] = relationship(
        back_populates="brand", cascade="all, delete-orphan", passive_deletes=True
    )


class Audience(Base):
    __tablename__ = "audiences"

    id: Mapped[uuid.UUID] = uuid_pk()
    brand_id: Mapped[uuid.UUID] = _brand_fk()
    label: Mapped[str] = mapped_column(String(120))
    age_min: Mapped[int] = mapped_column(Integer)
    age_max: Mapped[int] = mapped_column(Integer)
    interests: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    needs: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")

    brand: Mapped[Brand] = relationship(back_populates="audiences")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = uuid_pk()
    brand_id: Mapped[uuid.UUID] = _brand_fk()
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    benefits: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    # Seules sources admises pour ces sujets : le modèle n'a pas le droit d'en inventer.
    ingredients: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=list, server_default="{}"
    )
    sales_points: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=list, server_default="{}"
    )
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    brand: Mapped[Brand] = relationship(back_populates="products")
