import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, created_at_column, uuid_pk
from app.core.db_types import fk


class SocialAccount(Base):
    """Liaisons d'une marque avec Meta. Par Facebook : une Page et, s'il existe, le compte
    Instagram professionnel relié à cette Page. Par Instagram : le compte lui-même, sans
    Page (colonnes `ig_*`). Les jetons sont chiffrés."""

    __tablename__ = "social_accounts"

    id: Mapped[uuid.UUID] = uuid_pk()
    brand_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("brands.id", ondelete="CASCADE"), unique=True, index=True
    )
    user_token: Mapped[str | None] = mapped_column(Text, nullable=True)  # chiffré
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    page_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    page_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    page_token: Mapped[str | None] = mapped_column(Text, nullable=True)  # chiffré
    instagram_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    instagram_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Connexion directe avec Instagram.
    ig_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ig_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ig_token: Mapped[str | None] = mapped_column(Text, nullable=True)  # chiffré
    ig_token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = created_at_column()


class Publication(Base):
    """Trace d'une publication envoyée (ou refusée) sur un réseau."""

    __tablename__ = "publications"

    id: Mapped[uuid.UUID] = uuid_pk()
    content_id: Mapped[uuid.UUID] = fk("contents.id")
    version_id: Mapped[uuid.UUID | None] = fk(
        "content_versions.id", ondelete="SET NULL", nullable=True
    )
    platform: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20))  # "published" | "failed"
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    permalink: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = created_at_column()
