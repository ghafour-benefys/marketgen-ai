from fastapi import APIRouter, HTTPException, Response, status

from app.core.database import DbSession
from app.modules.auth.service import CurrentUser
from app.modules.brands.service import CurrentBrand
from app.modules.content import service as content_service
from app.modules.content.router import OwnedContent
from app.modules.social import service
from app.modules.social.schemas import (
    CallbackRequest,
    CallbackResult,
    ConnectUrl,
    PageChoice,
    PublicationRead,
    PublishRequest,
    SocialStatus,
)

router = APIRouter(tags=["social"])


@router.get("/brands/{brand_id}/social", response_model=SocialStatus)
async def social_status(brand: CurrentBrand, db: DbSession, meta: service.Meta):
    return await service.read_status(db, meta, brand.id)


@router.get("/brands/{brand_id}/social/connect-url", response_model=ConnectUrl)
async def connect_url(brand: CurrentBrand, user: CurrentUser, meta: service.Meta):
    """Adresse de connexion Facebook à ouvrir dans le navigateur."""
    return ConnectUrl(url=service.connect_url(meta, brand.id, user.id))


@router.post("/social/callback", response_model=CallbackResult)
async def callback(
    payload: CallbackRequest, user: CurrentUser, db: DbSession, meta: service.Meta
):
    brand_id, state = await service.finish_connection(
        db, meta, user.id, payload.code, payload.state
    )
    return CallbackResult(brand_id=brand_id, status=state)


@router.post("/brands/{brand_id}/social/page", response_model=SocialStatus)
async def choose_page(
    payload: PageChoice, brand: CurrentBrand, db: DbSession, meta: service.Meta
):
    return await service.choose_page(db, meta, brand.id, payload.page_id)


@router.delete("/brands/{brand_id}/social", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect(brand: CurrentBrand, db: DbSession, meta: service.Meta):
    await service.disconnect(db, meta, brand.id)


@router.post("/contents/{content_id}/publish", response_model=PublicationRead)
async def publish(
    owned: OwnedContent, db: DbSession, meta: service.Meta, payload: PublishRequest | None = None
):
    """Publie la version courante sur le réseau du contenu (Facebook ou Instagram)."""
    content, brief, _ = owned
    read = await content_service.read_content(db, content, brief)
    try:
        return await service.publish(
            db, meta, content, brief, read,
            confirm_warnings=(payload or PublishRequest()).confirm_warnings,
        )  # fmt: skip
    except service.WarningsNotConfirmedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce texte porte des avertissements « À vérifier avant publication ». "
            "Relisez-les et confirmez avant de publier.",
        ) from exc


@router.get("/contents/{content_id}/publications", response_model=list[PublicationRead])
async def publications(owned: OwnedContent, db: DbSession):
    content, _, _ = owned
    return await service.list_publications(db, content.id)


@router.get("/public/images/{token}.png", response_class=Response, include_in_schema=False)
async def public_image(token: str, db: DbSession):
    """Image servie sans connexion, par un lien signé de courte durée : c'est par ce lien
    qu'Instagram télécharge l'image à publier."""
    data = await service.public_image(db, token)
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image introuvable.")
    return Response(content=data, media_type="image/png")
