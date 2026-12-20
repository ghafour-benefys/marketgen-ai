import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, created_at_column, uuid_pk
from app.core.db_types import fk, objective_enum
from app.core.enums import Objective


class Brief(Base):
    __tablename__ = "briefs"

    id: Mapped[uuid.UUID] = uuid_pk()
    campaign_id: Mapped[uuid.UUID | None] = fk("campaigns.id", ondelete="SET NULL", nullable=True)
    brand_id: Mapped[uuid.UUID] = fk("brands.id")
    product_id: Mapped[uuid.UUID | None] = fk("products.id", ondelete="SET NULL", nullable=True)
    audience_id: Mapped[uuid.UUID | None] = fk("audiences.id", ondelete="SET NULL", nullable=True)
    objective: Mapped[Objective] = mapped_column(objective_enum)
    platforms: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    language: Mapped[str] = mapped_column(String(10))
    content_type: Mapped[str] = mapped_column(String(50))
    # Ton choisi pour cette génération ; NULL : ton de la marque.
    tone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # Sujet du post saisi dans le Studio (« lancement du sérum », « conseil beauté »…).
    topic: Mapped[str | None] = mapped_column(String(300), nullable=True)
    extra_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)


class Content(Base):
    """Une variante générée (plateforme × angle). Son texte vit dans ses versions."""

    __tablename__ = "contents"

    id: Mapped[uuid.UUID] = uuid_pk()
    brief_id: Mapped[uuid.UUID] = fk("briefs.id")
    platform: Mapped[str] = mapped_column(String(50))
    content_type: Mapped[str] = mapped_column(String(50))
    variant_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Accroche de la version courante, pour l'affichage en liste et la recherche.
    title: Mapped[str] = mapped_column(String(255), default="", server_default="")
    current_version_id: Mapped[uuid.UUID | None] = fk(
        "content_versions.id", ondelete="SET NULL", nullable=True, use_alter=True
    )
    created_at: Mapped[datetime] = created_at_column()


class ContentVersion(Base):
    __tablename__ = "content_versions"
    __table_args__ = (UniqueConstraint("content_id", "version_no"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    content_id: Mapped[uuid.UUID] = fk("contents.id")
    version_no: Mapped[int] = mapped_column(Integer)
    hook: Mapped[str] = mapped_column(Text, default="", server_default="")
    body: Mapped[str] = mapped_column(Text)
    cta: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hashtags: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    keywords: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    # Champs propres à une plateforme : email_subject, email_preview, video_script, pin_title.
    extras: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    source: Mapped[str] = mapped_column(String(30))  # "generated" | "manual" | "optimized"
    llm_call_id: Mapped[uuid.UUID | None] = fk("llm_calls.id", ondelete="SET NULL", nullable=True)
    created_at: Mapped[datetime] = created_at_column()


class ContentImage(Base):
    """Visuel d'un contenu : une seule image par contenu, remplacée quand on la refait."""

    __tablename__ = "content_images"

    id: Mapped[uuid.UUID] = uuid_pk()
    content_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contents.id", ondelete="CASCADE"), unique=True, index=True
    )
    # Version du texte dessinée sur l'image.
    version_id: Mapped[uuid.UUID | None] = fk(
        "content_versions.id", ondelete="SET NULL", nullable=True
    )
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    # "template" : dégradé de marque ; "ai" : image d'ambiance d'un modèle.
    background: Mapped[str] = mapped_column(String(20))
    provider: Mapped[str | None] = mapped_column(String(30), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = created_at_column()
