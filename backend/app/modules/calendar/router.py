import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.database import DbSession
from app.modules.auth.service import CurrentUser
from app.modules.brands.service import CurrentBrand
from app.modules.calendar import service
from app.modules.calendar.schemas import EntryCreate, EntryRead, EntryUpdate

router = APIRouter(tags=["calendar"])


def _not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


async def _owned_entry(entry_id: uuid.UUID, user: CurrentUser, db: DbSession):
    try:
        return await service.get_owned_entry(db, entry_id, user.id)
    except service.NotFoundError as exc:
        raise _not_found("Entrée de calendrier introuvable.") from exc


OwnedEntry = Annotated[tuple, Depends(_owned_entry)]


@router.get("/brands/{brand_id}/calendar", response_model=list[EntryRead])
async def list_entries(
    brand: CurrentBrand,
    db: DbSession,
    start: Annotated[datetime | None, Query(alias="from")] = None,
    end: Annotated[datetime | None, Query(alias="to")] = None,
):
    """Entrées de la marque, par date ; `from` inclus, `to` exclu."""
    return await service.list_entries(db, brand.id, start, end)


@router.post(
    "/brands/{brand_id}/calendar", response_model=EntryRead, status_code=status.HTTP_201_CREATED
)
async def create_entry(payload: EntryCreate, brand: CurrentBrand, db: DbSession):
    try:
        return await service.create_entry(db, brand.id, payload)
    except service.NotFoundError as exc:
        raise _not_found("Contenu introuvable pour cette marque.") from exc


@router.patch("/calendar/{entry_id}", response_model=EntryRead)
async def update_entry(payload: EntryUpdate, owned: OwnedEntry, db: DbSession):
    entry, brand_id = owned
    try:
        return await service.update_entry(db, entry, brand_id, payload)
    except service.TransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.delete("/calendar/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_entry(owned: OwnedEntry, db: DbSession):
    entry, _ = owned
    await service.delete_entry(db, entry)
