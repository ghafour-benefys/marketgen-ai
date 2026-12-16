"""Liaison d'une marque à Facebook / Instagram et publication directe d'un contenu."""

import base64
import contextlib
import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.enums import CalendarStatus
from app.core.planned_models import CalendarEntry
from app.modules.content import images as content_images
from app.modules.content.models import Brief, Content, ContentImage
from app.modules.content.schemas import ContentRead
from app.modules.social.meta import MetaClient, Page, SocialError
from app.modules.social.models import Publication, SocialAccount
from app.modules.social.schemas import NetworkState, PageOption, SocialStatus

logger = logging.getLogger(__name__)

PUBLISHABLE = ("facebook", "instagram")
STATE_MINUTES = 15
IMAGE_LINK_MINUTES = 20

NOT_CONFIGURED = (
    "La publication directe n'est pas activée : renseignez META_APP_ID, META_APP_SECRET et "
    "META_REDIRECT_URI dans .env."
)


class WarningsNotConfirmedError(Exception):
    """Le texte porte des avertissements et l'utilisateur ne les a pas confirmés."""


# --------------------------------------------------------------------------- #
# Client Meta et chiffrement des jetons
# --------------------------------------------------------------------------- #
@lru_cache
def _cached_client() -> MetaClient | None:
    settings = get_settings()
    if not (settings.meta_app_id and settings.meta_app_secret and settings.meta_redirect_uri):
        return None
    return MetaClient(
        app_id=settings.meta_app_id,
        app_secret=settings.meta_app_secret,
        redirect_uri=settings.meta_redirect_uri,
        version=settings.meta_graph_version,
    )


def get_meta_client() -> MetaClient | None:
    return _cached_client()


Meta = Annotated[MetaClient | None, Depends(get_meta_client)]


def _require(client: MetaClient | None) -> MetaClient:
    if client is None:
        raise SocialError(NOT_CONFIGURED, status_code=503)
    return client


def _cipher() -> Fernet:
    """Clé dérivée du secret du serveur : les jetons Meta ne sont jamais stockés en clair."""
    digest = hashlib.sha256(f"social-tokens:{get_settings().jwt_secret}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(value: str) -> str:
    return _cipher().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _cipher().decrypt(value.encode()).decode()
    except InvalidToken as error:
        raise SocialError(
            "La liaison enregistrée n'est plus lisible. Reconnectez le compte dans « Réseaux ».",
            status_code=409,
        ) from error


# --------------------------------------------------------------------------- #
# Jetons signés : retour de connexion et lien public d'image
# --------------------------------------------------------------------------- #
def _sign(claims: dict, minutes: int) -> str:
    settings = get_settings()
    claims = {**claims, "exp": int((datetime.now(UTC) + timedelta(minutes=minutes)).timestamp())}
    return jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _verify(token: str, purpose: str) -> dict:
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as error:
        raise SocialError("Lien expiré ou invalide. Recommencez.", status_code=400) from error
    if claims.get("purpose") != purpose:
        raise SocialError("Lien expiré ou invalide. Recommencez.", status_code=400)
    return claims


def connect_url(client: MetaClient | None, brand_id: uuid.UUID, user_id: uuid.UUID) -> str:
    state = _sign({"purpose": "social-connect", "brand": str(brand_id), "user": str(user_id)},
                  STATE_MINUTES)  # fmt: skip
    return _require(client).login_url(state)


def image_link(content_id: uuid.UUID) -> str | None:
    """Adresse publique et temporaire de l'image, pour qu'Instagram la télécharge."""
    settings = get_settings()
    if not settings.public_api_url:
        return None
    token = _sign({"purpose": "social-image", "content": str(content_id)}, IMAGE_LINK_MINUTES)
    base = settings.public_api_url.rstrip("/")
    return f"{base}{settings.api_prefix}/public/images/{token}.png"


async def public_image(db: AsyncSession, token: str) -> bytes | None:
    claims = _verify(token, "social-image")
    image = await content_images.get_image(db, uuid.UUID(claims["content"]))
    return image.data if image else None


# --------------------------------------------------------------------------- #
# Liaison
# --------------------------------------------------------------------------- #
async def get_account(db: AsyncSession, brand_id: uuid.UUID) -> SocialAccount | None:
    rows = await db.execute(select(SocialAccount).where(SocialAccount.brand_id == brand_id))
    return rows.scalar_one_or_none()


def _status(
    client: MetaClient | None, account: SocialAccount | None, pages: list[Page] | None = None
) -> SocialStatus:
    configured = client is not None
    if not configured:
        off = NetworkState(available=False, reason=NOT_CONFIGURED)
        return SocialStatus(configured=False, connected=False, facebook=off, instagram=off)
    if account is None:
        off = NetworkState(available=False, reason="Aucun compte relié pour cette marque.")
        return SocialStatus(configured=True, connected=False, facebook=off, instagram=off)
    if not account.page_id:
        off = NetworkState(available=False, reason="Choisissez la Page à utiliser.")
        facebook = instagram = off
    else:
        facebook = NetworkState(available=True, account=account.page_name)
        if not account.instagram_id:
            instagram = NetworkState(
                available=False,
                reason="Aucun compte Instagram professionnel n'est relié à cette Page Facebook.",
            )
        elif not get_settings().public_api_url:
            instagram = NetworkState(
                available=False,
                account=account.instagram_username,
                reason="Instagram télécharge l'image depuis Internet : la publication exige "
                "une adresse publique (PUBLIC_API_URL), donc un serveur en ligne.",
            )
        else:
            instagram = NetworkState(available=True, account=account.instagram_username)
    return SocialStatus(
        configured=True,
        connected=True,
        page_name=account.page_name,
        instagram_username=account.instagram_username,
        token_expires_at=account.token_expires_at,
        pages=[
            PageOption(id=page.id, name=page.name, instagram_username=page.instagram_username)
            for page in pages or []
        ],
        facebook=facebook,
        instagram=instagram,
    )


def _select(account: SocialAccount, page: Page) -> None:
    account.page_id = page.id
    account.page_name = page.name
    account.page_token = encrypt(page.access_token)
    account.instagram_id = page.instagram_id
    account.instagram_username = page.instagram_username


async def read_status(
    db: AsyncSession, client: MetaClient | None, brand_id: uuid.UUID
) -> SocialStatus:
    account = await get_account(db, brand_id)
    pages = None
    if client is not None and account is not None and not account.page_id:
        pages = await client.pages(decrypt(account.user_token))
    return _status(client, account, pages)


async def finish_connection(
    db: AsyncSession, client: MetaClient | None, user_id: uuid.UUID, code: str, state: str
) -> tuple[uuid.UUID, SocialStatus]:
    """Retour de Facebook : vérifie l'origine, échange le code et enregistre la liaison."""
    from app.modules.brands import service as brands_service

    client = _require(client)
    claims = _verify(state, "social-connect")
    if claims.get("user") != str(user_id):
        raise SocialError("Cette connexion a été lancée depuis un autre compte.", status_code=403)
    brand_id = uuid.UUID(claims["brand"])
    if await brands_service.get_brand(db, brand_id, user_id) is None:
        raise SocialError("Marque introuvable.", status_code=404)

    token, expires_in = await client.exchange_code(code)
    pages = await client.pages(token)
    if not pages:
        raise SocialError(
            "Aucune Page Facebook n'a été autorisée. Recommencez en cochant la Page à utiliser "
            "(un compte Instagram doit être professionnel et relié à cette Page).",
            status_code=409,
        )
    account = await get_account(db, brand_id)
    if account is None:
        account = SocialAccount(brand_id=brand_id, user_token="")
        db.add(account)
    account.user_token = encrypt(token)
    account.token_expires_at = (
        datetime.now(UTC) + timedelta(seconds=int(expires_in)) if expires_in else None
    )
    account.page_id = account.page_name = account.page_token = None
    account.instagram_id = account.instagram_username = None
    if len(pages) == 1:
        _select(account, pages[0])
    await db.commit()
    return brand_id, _status(client, account, pages if len(pages) > 1 else None)


async def choose_page(
    db: AsyncSession, client: MetaClient | None, brand_id: uuid.UUID, page_id: str
) -> SocialStatus:
    client = _require(client)
    account = await get_account(db, brand_id)
    if account is None:
        raise SocialError("Aucun compte relié pour cette marque.", status_code=409)
    pages = await client.pages(decrypt(account.user_token))
    page = next((item for item in pages if item.id == page_id), None)
    if page is None:
        raise SocialError("Cette Page n'est pas dans la liste autorisée.", status_code=404)
    _select(account, page)
    await db.commit()
    return _status(client, account)


async def disconnect(db: AsyncSession, client: MetaClient | None, brand_id: uuid.UUID) -> None:
    account = await get_account(db, brand_id)
    if account is None:
        return
    if client is not None:
        with contextlib.suppress(SocialError):  # liaison illisible : on la supprime quand même
            await client.revoke(decrypt(account.user_token))
    await db.delete(account)
    await db.commit()


# --------------------------------------------------------------------------- #
# Publication
# --------------------------------------------------------------------------- #
def caption(content: ContentRead) -> str:
    """Texte publié : accroche, corps, appel à l'action, hashtags."""
    version = content.version
    parts = [version.hook, version.body]
    if version.cta:
        parts.append(version.cta)
    if version.hashtags:
        parts.append(" ".join(f"#{tag}" for tag in version.hashtags))
    return "\n\n".join(part.strip() for part in parts if part and part.strip())


async def list_publications(db: AsyncSession, content_id: uuid.UUID) -> list[Publication]:
    rows = await db.execute(
        select(Publication)
        .where(Publication.content_id == content_id)
        .order_by(Publication.created_at.desc())
    )
    return list(rows.scalars())


async def publish(
    db: AsyncSession,
    client: MetaClient | None,
    content: Content,
    brief: Brief,
    read: ContentRead,
    *,
    confirm_warnings: bool,
) -> Publication:
    client = _require(client)
    platform = content.platform
    if platform not in PUBLISHABLE:
        raise SocialError(
            "La publication directe existe pour Facebook et Instagram seulement.", status_code=422
        )
    if (read.version.fact_checks or read.version.warnings) and not confirm_warnings:
        raise WarningsNotConfirmedError
    account = await get_account(db, brief.brand_id)
    state = getattr(_status(client, account), platform)
    if not state.available:
        raise SocialError(state.reason or "Publication impossible.", status_code=409)

    image = (
        await db.execute(select(ContentImage).where(ContentImage.content_id == content.id))
    ).scalar_one_or_none()
    if platform == "instagram" and image is None:
        raise SocialError(
            "Instagram exige une image : créez d'abord l'image de ce contenu.", status_code=409
        )
    text = caption(read)
    page_token = decrypt(account.page_token)
    publication = Publication(
        content_id=content.id, version_id=read.version.id, platform=platform, status="failed"
    )
    try:
        if platform == "facebook":
            done = await client.publish_facebook(
                account.page_id, page_token, text, image.data if image else None
            )
        else:
            done = await client.publish_instagram(
                account.instagram_id, page_token, text, image_link(content.id)
            )
    except SocialError as error:
        publication.error = error.message
        db.add(publication)
        await db.commit()
        raise
    publication.status = "published"
    publication.external_id = done.external_id
    publication.permalink = done.permalink
    db.add(publication)
    # Les entrées de calendrier planifiées pour ce contenu passent à « publié ».
    now = datetime.now(UTC)
    entries = await db.execute(
        select(CalendarEntry).where(
            CalendarEntry.content_id == content.id,
            CalendarEntry.status == CalendarStatus.scheduled,
        )
    )
    for entry in entries.scalars():
        entry.status = CalendarStatus.published
        entry.published_at = now
    await db.commit()
    await db.refresh(publication)
    return publication


