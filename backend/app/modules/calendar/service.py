"""Calendrier éditorial (M8) : planifier un contenu, suivre son statut.

Le calendrier organise le travail ; il ne publie rien tout seul. Une entrée suit le
parcours brouillon → validé → planifié → publié : un contenu ne peut pas être planifié
sans avoir été validé par une personne.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import CalendarStatus
from app.core.planned_models import CalendarEntry
from app.modules.brands import service as brands_service
from app.modules.calendar.schemas import EntryCreate, EntryRead, EntryUpdate
from app.modules.content.models import Brief, Content, ContentImage


class NotFoundError(Exception):
    pass


class TransitionError(Exception):
    """Changement de statut refusé ; le message est affichable tel quel."""


S = CalendarStatus
TRANSITIONS: dict[CalendarStatus, tuple[CalendarStatus, ...]] = {
    S.draft: (S.validated,),
    S.validated: (S.scheduled, S.draft),
    S.scheduled: (S.published, S.validated, S.draft),
    S.published: (S.scheduled,),
}
LABELS = {
    S.draft: "brouillon",
    S.validated: "validé",
    S.scheduled: "planifié",
    S.published: "publié",
}
PILLAR_BY_VARIANT = {
    "promotional": "promo",
    "informative": "educational",
    "emotional": "engaging",
}


def _read(entry: CalendarEntry, content: Content, brief: Brief, has_image: bool) -> EntryRead:
    return EntryRead(
        id=entry.id,
        content_id=entry.content_id,
        brand_id=brief.brand_id,
        scheduled_at=entry.scheduled_at,
        platform=entry.platform,
        status=entry.status,
        pillar=entry.pillar,
        published_at=entry.published_at,
        title=content.title,
        variant_type=content.variant_type,
        language=brief.language,
        has_image=has_image,
        next_statuses=list(TRANSITIONS[entry.status]),
    )


def _rows(brand_id: uuid.UUID):
    image = (
        select(ContentImage.id)
        .where(ContentImage.content_id == Content.id)
        .correlate(Content)
        .exists()
    )
    return (
        select(CalendarEntry, Content, Brief, image)
        .join(Content, CalendarEntry.content_id == Content.id)
        .join(Brief, Content.brief_id == Brief.id)
        .where(Brief.brand_id == brand_id)
    )


async def list_entries(
    db: AsyncSession,
    brand_id: uuid.UUID,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[EntryRead]:
    statement = _rows(brand_id).order_by(CalendarEntry.scheduled_at, CalendarEntry.platform)
    if start is not None:
        statement = statement.where(CalendarEntry.scheduled_at >= start)
    if end is not None:
        statement = statement.where(CalendarEntry.scheduled_at < end)
    return [_read(*row) for row in (await db.execute(statement)).all()]


async def _read_one(db: AsyncSession, brand_id: uuid.UUID, entry_id: uuid.UUID) -> EntryRead:
    row = (await db.execute(_rows(brand_id).where(CalendarEntry.id == entry_id))).one()
    return _read(*row)


async def create_entry(db: AsyncSession, brand_id: uuid.UUID, payload: EntryCreate) -> EntryRead:
    found = await db.execute(
        select(Content)
        .join(Brief, Content.brief_id == Brief.id)
        .where(Content.id == payload.content_id, Brief.brand_id == brand_id)
    )
    content = found.scalar_one_or_none()
    if content is None:
        raise NotFoundError
    entry = CalendarEntry(
        content_id=content.id,
        scheduled_at=payload.scheduled_at,
        platform=content.platform,
        status=CalendarStatus.draft,
        pillar=payload.pillar or PILLAR_BY_VARIANT.get(content.variant_type or ""),
    )
    db.add(entry)
    await db.commit()
    return await _read_one(db, brand_id, entry.id)


async def get_owned_entry(
    db: AsyncSession, entry_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[CalendarEntry, uuid.UUID]:
    """(entrée, identifiant de la marque) si l'entrée appartient à l'utilisateur."""
    row = (
        await db.execute(
            select(CalendarEntry, Brief.brand_id)
            .join(Content, CalendarEntry.content_id == Content.id)
            .join(Brief, Content.brief_id == Brief.id)
            .where(CalendarEntry.id == entry_id)
        )
    ).one_or_none()
    if row is None or await brands_service.get_brand(db, row[1], user_id) is None:
        raise NotFoundError
    return row[0], row[1]


def change_status(entry: CalendarEntry, target: CalendarStatus) -> None:
    if target == entry.status:
        return
    if target not in TRANSITIONS[entry.status]:
        if target in (S.scheduled, S.published) and entry.status == S.draft:
            raise TransitionError(
                "Validez d'abord ce contenu : un brouillon ne peut pas être planifié ni publié."
            )
        raise TransitionError(
            f"Un contenu « {LABELS[entry.status]} » ne peut pas passer à « {LABELS[target]} »."
        )
    entry.status = target
    entry.published_at = datetime.now(UTC) if target == S.published else None


async def update_entry(
    db: AsyncSession, entry: CalendarEntry, brand_id: uuid.UUID, payload: EntryUpdate
) -> EntryRead:
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("scheduled_at") is not None:
        entry.scheduled_at = changes["scheduled_at"]
    if "pillar" in changes:
        entry.pillar = changes["pillar"]
    if changes.get("status") is not None:
        change_status(entry, changes["status"])
    await db.commit()
    return await _read_one(db, brand_id, entry.id)


async def delete_entry(db: AsyncSession, entry: CalendarEntry) -> None:
    await db.delete(entry)
    await db.commit()
