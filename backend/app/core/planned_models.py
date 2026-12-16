"""Tables transverses ou réservées aux phases suivantes (campagnes, scores,
recommandations, visuels, calendrier, métriques) et journal des appels LLM.

Elles sont créées dès la première migration pour figer le schéma. Chaque modèle
rejoindra le `models.py` de son module quand celui-ci sera développé (briefs,
contenus et versions vivent désormais dans `app/modules/content/models.py`).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, created_at_column, uuid_pk
from app.core.db_types import fk, objective_enum
from app.core.enums import CalendarStatus, Objective


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[uuid.UUID] = uuid_pk()
    brand_id: Mapped[uuid.UUID] = fk("brands.id")
    name: Mapped[str] = mapped_column(String(160))
    objective: Mapped[Objective] = mapped_column(objective_enum)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="draft", server_default="draft")


class QualityScore(Base):
    __tablename__ = "quality_scores"

    id: Mapped[uuid.UUID] = uuid_pk()
    version_id: Mapped[uuid.UUID] = fk("content_versions.id")
    total: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    criteria: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    rubric_version: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = created_at_column()


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[uuid.UUID] = uuid_pk()
    version_id: Mapped[uuid.UUID] = fk("content_versions.id")
    category: Mapped[str] = mapped_column(String(50))
    message: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(20))
    applied: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class Visual(Base):
    __tablename__ = "visuals"

    id: Mapped[uuid.UUID] = uuid_pk()
    version_id: Mapped[uuid.UUID] = fk("content_versions.id")
    prompt: Mapped[str] = mapped_column(Text)
    format: Mapped[str] = mapped_column(String(30))
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", server_default="pending")


class CalendarEntry(Base):
    __tablename__ = "calendar_entries"

    id: Mapped[uuid.UUID] = uuid_pk()
    content_id: Mapped[uuid.UUID] = fk("contents.id")
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    platform: Mapped[str] = mapped_column(String(50))
    status: Mapped[CalendarStatus] = mapped_column(
        Enum(CalendarStatus, name="calendar_status"),
        default=CalendarStatus.draft,
        server_default=CalendarStatus.draft.value,
    )
    pillar: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # Renseigné quand l'entrée passe au statut « published ».
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PerformanceMetric(Base):
    __tablename__ = "performance_metrics"

    id: Mapped[uuid.UUID] = uuid_pk()
    content_id: Mapped[uuid.UUID] = fk("contents.id")
    date: Mapped[date] = mapped_column(Date)
    impressions: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    reach: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    clicks: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    likes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    comments: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    shares: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    source: Mapped[str] = mapped_column(String(50))


class LlmCall(Base):
    __tablename__ = "llm_calls"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    task: Mapped[str] = mapped_column(String(50))
    # Fournisseur et modèle qui ont réellement répondu (après un éventuel repli).
    provider: Mapped[str | None] = mapped_column(String(30), nullable=True)
    model: Mapped[str] = mapped_column(String(100))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=0, server_default="0")
    created_at: Mapped[datetime] = created_at_column()
