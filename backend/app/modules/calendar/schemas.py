import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, field_validator

from app.core.enums import CalendarStatus

# Pilier éditorial : sert à équilibrer promotion, pédagogie et engagement.
Pillar = Literal["promo", "educational", "engaging"]


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ValueError("la date doit préciser son fuseau horaire")
    return value


class EntryCreate(BaseModel):
    content_id: uuid.UUID
    scheduled_at: datetime
    pillar: Pillar | None = None

    _scheduled_at = field_validator("scheduled_at")(_aware)


class EntryUpdate(BaseModel):
    scheduled_at: datetime | None = None
    status: CalendarStatus | None = None
    pillar: Pillar | None = None

    _scheduled_at = field_validator("scheduled_at")(_aware)


class EntryRead(BaseModel):
    id: uuid.UUID
    content_id: uuid.UUID
    brand_id: uuid.UUID
    scheduled_at: datetime
    platform: str
    status: CalendarStatus
    pillar: str | None
    published_at: datetime | None
    # Repères du contenu planifié (version courante).
    title: str
    variant_type: str | None
    language: str
    has_image: bool
    # Statuts vers lesquels cette entrée peut passer.
    next_statuses: list[CalendarStatus]
