import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.ai.gateway import Gateway
from app.ai.quota import AIQuota
from app.core.config import get_settings
from app.core.database import DbSession
from app.modules.auth.service import CurrentUser
from app.modules.brands.service import CurrentBrand
from app.modules.content import export, images, optimization, service
from app.modules.content.schemas import (
    BriefCreate,
    BriefRead,
    ContentRead,
    ContentUpdate,
    ImageCreate,
    ImageRead,
    OptimizeRequest,
    Platform,
    QualityScoreRead,
    RecommendationRead,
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


async def _owned_version(version_id: uuid.UUID, user: CurrentUser, db: DbSession):
    try:
        return await service.get_owned_version(db, version_id, user.id)
    except service.NotFoundError as exc:
        raise _not_found("Version introuvable.") from exc


OwnedVersion = Annotated[tuple, Depends(_owned_version)]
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
async def generate(
    owned: OwnedBrief, user: CurrentUser, db: DbSession, gateway: Gateway, analyze: bool = False
):
    """Trois variantes par plateforme. analyze=true complète la note locale avec l'IA."""
    brief, brand = owned
    return await service.generate_brief(db, gateway, brief, brand, user.id, analyze=analyze)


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
async def regenerate(
    owned: OwnedContent, user: CurrentUser, db: DbSession, gateway: Gateway, analyze: bool = False
):
    content, brief, brand = owned
    return await service.regenerate_content(
        db, gateway, content, brief, brand, user.id, analyze=analyze
    )


@router.post("/versions/{version_id}/analyze", response_model=QualityScoreRead)
async def analyze_version(
    version_id: uuid.UUID, user: CurrentUser, db: DbSession, gateway: Gateway
):
    """Complète la note de cette version et réutilise toute analyse déjà disponible."""
    try:
        return await service.analyze_version(db, gateway, version_id, user)
    except service.NotFoundError as exc:
        raise _not_found("Version introuvable.") from exc


@router.get("/versions/{version_id}/recommendations", response_model=list[RecommendationRead])
async def list_recommendations(owned: OwnedVersion, db: DbSession):
    """Conseils de la version demandée, sans appel au modèle."""
    version, _, _, _ = owned
    return await service.list_recommendations(db, version)


@router.post("/versions/{version_id}/optimize", response_model=ContentRead)
async def optimize_version(
    owned: OwnedVersion,
    user: CurrentUser,
    db: DbSession,
    gateway: Gateway,
    payload: OptimizeRequest | None = None,
):
    """Crée une version révisée à partir des conseils sélectionnés ou de tous par défaut."""
    try:
        return await service.optimize_version(
            db, gateway, *owned, user, payload.categories if payload else None
        )
    except optimization.InvalidSelection as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/contents/{content_id}/keywords", response_model=ContentRead, dependencies=[AIQuota]
)
async def suggest_keywords(
    owned: OwnedContent, user: CurrentUser, db: DbSession, gateway: Gateway
):
    """Mots-clés et hashtags (général, niche, marque) proposés pour la version courante."""
    content, brief, brand = owned
    if content.platform == "email":
        raise HTTPException(
            status_code=422,
            detail="Les e-mails n'utilisent pas de hashtags.",
        )
    return await service.suggest_keywords(db, gateway, content, brief, brand, user.id)


@router.patch("/contents/{content_id}", response_model=ContentRead)
async def update_content(payload: ContentUpdate, owned: OwnedContent, db: DbSession):
    content, brief, brand = owned
    return await service.update_content(db, content, brief, brand, payload)


# --------------------------------------------------------------------------- #
# Visuel du post
# --------------------------------------------------------------------------- #
@router.post("/contents/{content_id}/image", response_model=ImageRead, dependencies=[AIQuota])
async def create_image(
    owned: OwnedContent,
    user: CurrentUser,
    db: DbSession,
    provider: images.ImageProvider,
    payload: ImageCreate | None = None,
):
    """Crée (ou refait) l'image du contenu à partir de la version courante du texte."""
    content, brief, brand = owned
    mode = (payload or ImageCreate()).background
    return await images.create_image(db, content, brief, brand, user.id, mode, provider)


@router.get("/contents/{content_id}/image/info", response_model=ImageRead)
async def image_info(owned: OwnedContent, db: DbSession):
    content, _, _ = owned
    image = await images.get_image(db, content.id)
    if image is None:
        raise _not_found("Ce contenu n'a pas encore d'image.")
    return images.image_read(image, content)


@router.get("/contents/{content_id}/image", response_class=Response)
async def download_image(owned: OwnedContent, db: DbSession):
    content, _, _ = owned
    image = await images.get_image(db, content.id)
    if image is None:
        raise _not_found("Ce contenu n'a pas encore d'image.")
    return Response(
        content=image.data,
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )


# --------------------------------------------------------------------------- #
# Export PDF / TXT
# --------------------------------------------------------------------------- #
ExportFormat = Annotated[Literal["pdf", "txt"], Query(alias="format")]


async def _export(db, brand, contents, file_format: str, name: str) -> Response:
    """Fichier téléchargeable des contenus, rangés par réseau puis par angle."""
    try:
        zone = ZoneInfo(get_settings().app_timezone)
    except Exception:  # fuseau inconnu ou base tz absente : heure UTC
        zone = UTC
    now = datetime.now(zone)
    if file_format == "txt":
        body: bytes = export.export_txt(brand.name, contents, now).encode("utf-8")
        media_type = "text/plain; charset=utf-8"
    else:
        pictures = await images.load_images(db, [content.id for content in contents])
        body = export.export_pdf(brand.name, contents, now, pictures)
        media_type = "application/pdf"
    return Response(
        content=body,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{name}.{file_format}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/contents/{content_id}/export", response_class=Response)
async def export_content(owned: OwnedContent, db: DbSession, file_format: ExportFormat = "pdf"):
    content, brief, brand = owned
    read = await service.read_content(db, content, brief)
    return await _export(db, brand, [read], file_format, f"contenu-{content.platform}")


@router.get("/brands/{brand_id}/contents/export", response_class=Response)
async def export_contents(
    brand: CurrentBrand,
    db: DbSession,
    file_format: ExportFormat = "pdf",
    platform: Annotated[Platform | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
):
    """Tous les contenus de la marque (ou ceux du filtre), dans un seul fichier."""
    contents = await service.list_contents(db, brand.id, platform, q)
    if not contents:
        raise _not_found("Aucun contenu à exporter.")
    return await _export(db, brand, contents, file_format, "contenus")
