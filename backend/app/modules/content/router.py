import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.ai.gateway import Gateway
from app.ai.quota import AIQuota
from app.core.database import DbSession
from app.modules.auth.service import CurrentUser
from app.modules.brands.service import CurrentBrand
from app.modules.content import service
from app.modules.content.schemas import (
    BriefCreate,
    BriefRead,
    ContentRead,
    ContentUpdate,
    Platform,
    VersionRead,
)

router = APIRouter(tags=["content"])


def _not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


async def _owned_brief(brief_id: uuid.UUID, user: CurrentUser, db: DbSession):
    try:
        return await service.get_owned_brief(db, brief_id, user.id)
    except service.NotFoundError as exc:
        raise _not_found("Brief introuvable.") from exc


async def _owned_content(content_id: uuid.UUID, user: CurrentUser, db: DbSession):
    try:
        return await service.get_owned_content(db, content_id, user.id)
    except service.NotFoundError as exc:
        raise _not_found("Contenu introuvable.") from exc


OwnedBrief = Annotated[tuple, Depends(_owned_brief)]
OwnedContent = Annotated[tuple, Depends(_owned_content)]


# --------------------------------------------------------------------------- #
# Briefs et génération
# --------------------------------------------------------------------------- #
@router.post(
    "/brands/{brand_id}/briefs", response_model=BriefRead, status_code=status.HTTP_201_CREATED
)
async def create_brief(payload: BriefCreate, brand: CurrentBrand, db: DbSession):
    try:
        return await service.create_brief(db, brand.id, payload)
    except service.NotFoundError as exc:
        raise _not_found(str(exc)) from exc


@router.post(
    "/briefs/{brief_id}/generate",
    response_model=list[ContentRead],
    status_code=status.HTTP_201_CREATED,
    dependencies=[AIQuota],
)
async def generate(owned: OwnedBrief, user: CurrentUser, db: DbSession, gateway: Gateway):
    """Pour chaque plateforme du brief : 3 variantes (emotional, informative, promotional)."""
    brief, brand = owned
    return await service.generate_brief(db, gateway, brief, brand, user.id)


# --------------------------------------------------------------------------- #
# Bibliothèque
# --------------------------------------------------------------------------- #
@router.get("/brands/{brand_id}/contents", response_model=list[ContentRead])
async def list_contents(
    brand: CurrentBrand,
    db: DbSession,
    platform: Annotated[Platform | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
):
    return await service.list_contents(db, brand.id, platform, q)


@router.get("/contents/{content_id}/versions", response_model=list[VersionRead])
async def list_versions(owned: OwnedContent, db: DbSession):
    content, brief, _ = owned
    return await service.list_versions(db, content, brief)


@router.post(
    "/contents/{content_id}/regenerate", response_model=ContentRead, dependencies=[AIQuota]
)
async def regenerate(owned: OwnedContent, user: CurrentUser, db: DbSession, gateway: Gateway):
    content, brief, brand = owned
    return await service.regenerate_content(db, gateway, content, brief, brand, user.id)


@router.patch("/contents/{content_id}", response_model=ContentRead)
async def update_content(payload: ContentUpdate, owned: OwnedContent, db: DbSession):
    content, brief, _ = owned
    return await service.update_content(db, content, brief, payload)
