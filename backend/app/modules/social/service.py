"""Liaison d'une marque à Facebook / Instagram et publication directe d'un contenu."""

import base64
import contextlib
import hashlib
import io
import logging
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends
from jose import JWTError, jwt
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.enums import CalendarStatus
from app.core.planned_models import CalendarEntry
from app.modules.content import images as content_images
from app.modules.content.models import Brief, Content, ContentImage
from app.modules.content.schemas import ContentRead
from app.modules.social.meta import InstagramClient, MetaClient, Page, SocialError
from app.modules.social.models import Publication, SocialAccount
from app.modules.social.schemas import NetworkState, PageOption, SocialStatus
from app.modules.social.setup import social_setup

logger = logging.getLogger(__name__)

PUBLISHABLE = ("facebook", "instagram")
STATE_MINUTES = 15
IMAGE_LINK_MINUTES = 20

REFRESH_BEFORE = timedelta(days=20)  # jeton Instagram prolongé à l'approche de l'échéance

NOT_CONFIGURED = (
    "La publication directe n'est pas activée : renseignez META_APP_ID, META_APP_SECRET et "
    "META_REDIRECT_URI dans .env."
)
INSTAGRAM_NOT_CONFIGURED = (
    "La connexion avec Instagram n'est pas activée : renseignez INSTAGRAM_APP_ID, "
    "INSTAGRAM_APP_SECRET et INSTAGRAM_REDIRECT_URI dans .env (ou META_APP_ID, "
    "META_APP_SECRET et META_REDIRECT_URI pour passer par une Page Facebook)."
)
NO_PUBLIC_ADDRESS = (
    "Instagram doit pouvoir télécharger le visuel. Configurez SOCIAL_PUBLIC_URL "
    "pour le relais local ou PUBLIC_API_URL pour une API publique en HTTPS."
)


class WarningsNotConfirmedError(Exception):
    """Le texte porte des avertissements et l'utilisateur ne les a pas confirmés."""


# --------------------------------------------------------------------------- #
# Client Meta et chiffrement des jetons
# --------------------------------------------------------------------------- #
@lru_cache
def _cached_client() -> MetaClient | None:
    settings = get_settings()
    setup = social_setup(settings)
    if setup.facebook_missing:
        return None
    return MetaClient(
        app_id=settings.meta_app_id.strip(),
        app_secret=settings.meta_app_secret.strip(),
        redirect_uri=setup.facebook_redirect_uri,
        version=settings.meta_graph_version,
        config_id=settings.meta_login_config_id,
    )


def get_meta_client() -> MetaClient | None:
    return _cached_client()


Meta = Annotated[MetaClient | None, Depends(get_meta_client)]


@lru_cache
def _cached_instagram() -> InstagramClient | None:
    settings = get_settings()
    setup = social_setup(settings)
    if setup.instagram_missing:
        return None
    return InstagramClient(
        app_id=settings.instagram_app_id.strip(),
        app_secret=settings.instagram_app_secret.strip(),
        redirect_uri=setup.instagram_redirect_uri,
        version=settings.meta_graph_version,
    )


def get_instagram_client() -> InstagramClient | None:
    return _cached_instagram()


Insta = Annotated[InstagramClient | None, Depends(get_instagram_client)]


def _require(client, message: str = NOT_CONFIGURED):
    if client is None:
        raise SocialError(message, status_code=503)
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


def _verify(token: str, *purposes: str) -> dict:
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as error:
        raise SocialError("Lien expiré ou invalide. Recommencez.", status_code=400) from error
    if claims.get("purpose") not in purposes:
        raise SocialError("Lien expiré ou invalide. Recommencez.", status_code=400)
    return claims


def connect_url(
    meta: MetaClient | None,
    insta: InstagramClient | None,
    brand_id: uuid.UUID,
    user_id: uuid.UUID,
    network: str = "facebook",
) -> str:
    """Adresse de connexion : chez Facebook (Page) ou directement chez Instagram."""
    claims = {"brand": str(brand_id), "user": str(user_id)}
    if network == "instagram":
        client = _require(insta, INSTAGRAM_NOT_CONFIGURED)
        return client.login_url(_sign({**claims, "purpose": "instagram-connect"}, STATE_MINUTES))
    return _require(meta).login_url(_sign({**claims, "purpose": "social-connect"}, STATE_MINUTES))


def image_link(image: ContentImage) -> str:
    """Un lien signé ne doit jamais donner accès à un autre visuel de ce contenu."""
    settings = get_settings()
    base = social_setup(settings).public_api_url
    if not base:
        raise SocialError(NO_PUBLIC_ADDRESS, status_code=409)
    token = _sign(
        {
            "purpose": "social-image",
            "content": str(image.content_id),
            "version": str(image.version_id),
            "created": image.created_at.isoformat(),
        },
        IMAGE_LINK_MINUTES,
    )
    return f"{base}{settings.api_prefix}/public/images/{token}.jpg"


async def public_image(db: AsyncSession, token: str) -> bytes | None:
    """Image en JPEG : c'est le seul format d'image qu'Instagram accepte."""
    claims = _verify(token, "social-image")
    image = await content_images.get_image(db, uuid.UUID(claims["content"]))
    if (
        image is None
        or claims.get("version") != str(image.version_id)
        or claims.get("created") != image.created_at.isoformat()
    ):
        return None
    output = io.BytesIO()
    Image.open(io.BytesIO(image.data)).convert("RGB").save(output, "JPEG", quality=92)
    return output.getvalue()


# --------------------------------------------------------------------------- #
# Liaison
# --------------------------------------------------------------------------- #
async def get_account(db: AsyncSession, brand_id: uuid.UUID) -> SocialAccount | None:
    rows = await db.execute(select(SocialAccount).where(SocialAccount.brand_id == brand_id))
    return rows.scalar_one_or_none()


def _off(reason: str, account: str | None = None) -> NetworkState:
    return NetworkState(available=False, account=account, reason=reason)


def _expired(expires_at: datetime | None) -> bool:
    return expires_at is not None and expires_at <= datetime.now(UTC)


def _status(
    meta: MetaClient | None,
    insta: InstagramClient | None,
    account: SocialAccount | None,
    pages: list[Page] | None = None,
) -> SocialStatus:
    by_facebook = bool(meta and account and account.user_token)
    by_instagram = bool(insta and account and account.ig_token)
    setup = social_setup(get_settings())
    nothing = "Aucun compte relié pour cette marque."

    if meta is None:
        facebook = _off(NOT_CONFIGURED)
    elif not by_facebook:
        facebook = _off(nothing)
    elif _expired(account.token_expires_at):
        facebook = _off("Autorisation expirée. Reconnectez Facebook.", account.page_name)
    elif not account.page_id:
        facebook = _off("Choisissez la Page à utiliser.")
    elif not account.page_token:
        facebook = _off("Accès à la Page indisponible. Reconnectez Facebook.", account.page_name)
    else:
        facebook = NetworkState(available=True, account=account.page_name)

    # Instagram : la connexion directe d'abord, sinon le compte relié à la Page.
    username = None
    if by_instagram:
        username = account.ig_username or "compte Instagram"
    elif by_facebook and account.page_id and account.instagram_id:
        username = account.instagram_username or "compte Instagram"
    if username:
        if by_instagram and _expired(account.ig_token_expires_at):
            instagram = _off("Autorisation expirée. Reconnectez Instagram.", username)
        elif not by_instagram and not facebook.available:
            instagram = _off("Reconnectez la Page Facebook associée à Instagram.", username)
        elif not setup.public_api_url:
            instagram = _off(NO_PUBLIC_ADDRESS, username)
        else:
            instagram = NetworkState(available=True, account=username)
    elif meta is None and insta is None:
        instagram = _off(INSTAGRAM_NOT_CONFIGURED)
    elif by_facebook and not account.page_id:
        instagram = _off("Choisissez la Page à utiliser.")
    elif by_facebook:
        instagram = _off("Aucun compte Instagram professionnel n'est relié à cette Page Facebook.")
    else:
        instagram = _off(nothing)

    return SocialStatus(
        setup=setup,
        configured=meta is not None or insta is not None,
        connected=by_facebook or by_instagram,
        facebook_configured=meta is not None,
        facebook_connected=by_facebook,
        instagram_configured=insta is not None,
        instagram_connected=by_instagram,
        instagram_token_expires_at=account.ig_token_expires_at if by_instagram else None,
        page_name=account.page_name if by_facebook else None,
        instagram_username=(
            account.ig_username
            if by_instagram
            else account.instagram_username if by_facebook else None
        ),
        token_expires_at=account.token_expires_at if by_facebook else None,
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


def _expiry(expires_in: int | None) -> datetime | None:
    return datetime.now(UTC) + timedelta(seconds=int(expires_in)) if expires_in else None


async def _account_for(db: AsyncSession, brand_id: uuid.UUID) -> SocialAccount:
    account = await get_account(db, brand_id)
    if account is None:
        account = SocialAccount(brand_id=brand_id)
        db.add(account)
    return account


async def read_status(
    db: AsyncSession, meta: MetaClient | None, insta: InstagramClient | None, brand_id: uuid.UUID
) -> SocialStatus:
    account = await get_account(db, brand_id)
    pages = None
    if (
        meta is not None
        and account is not None
        and account.user_token
        and not account.page_id
        and not _expired(account.token_expires_at)
    ):
        try:
            pages = await meta.pages(decrypt(account.user_token))
        except SocialError:
            # Une panne Facebook ne doit pas empêcher la gestion du compte Instagram direct.
            state = _status(meta, insta, account)
            state.facebook = _off("Pages indisponibles. Actualisez ou reconnectez Facebook.")
            return state
        if not pages:
            state = _status(meta, insta, account)
            state.facebook = _off("Aucune Page autorisée. Reconnectez Facebook.")
            return state
    return _status(meta, insta, account, pages)


async def finish_connection(
    db: AsyncSession,
    meta: MetaClient | None,
    insta: InstagramClient | None,
    user_id: uuid.UUID,
    code: str,
    state: str,
) -> tuple[uuid.UUID, SocialStatus]:
    """Retour de Facebook ou d'Instagram : vérifie l'origine, échange le code et enregistre
    la liaison. L'état signé dit de quel réseau revient l'utilisateur."""
    from app.modules.brands import service as brands_service

    claims = _verify(state, "social-connect", "instagram-connect")
    direct = claims["purpose"] == "instagram-connect"
    client = _require(insta, INSTAGRAM_NOT_CONFIGURED) if direct else _require(meta)
    if claims.get("user") != str(user_id):
        raise SocialError("Cette connexion a été lancée depuis un autre compte.", status_code=403)
    brand_id = uuid.UUID(claims["brand"])
    if await brands_service.get_brand(db, brand_id, user_id) is None:
        raise SocialError("Marque introuvable.", status_code=404)

    if direct:
        login = await client.login(code)
        account = await _account_for(db, brand_id)
        account.ig_user_id = login.user_id
        account.ig_username = login.username
        account.ig_token = encrypt(login.token)
        account.ig_token_expires_at = _expiry(login.expires_in)
        await db.commit()
        return brand_id, _status(meta, insta, account)

    token, expires_in = await client.exchange_code(code)
    pages = await client.pages(token)
    if not pages:
        raise SocialError(
            "Aucune Page Facebook n'a été autorisée. Recommencez en cochant la Page à utiliser "
            "(un compte Instagram doit être professionnel et relié à cette Page).",
            status_code=409,
        )
    account = await _account_for(db, brand_id)
    account.user_token = encrypt(token)
    account.token_expires_at = _expiry(expires_in)
    account.page_id = account.page_name = account.page_token = None
    account.instagram_id = account.instagram_username = None
    if len(pages) == 1:
        _select(account, pages[0])
    await db.commit()
    return brand_id, _status(meta, insta, account, pages if len(pages) > 1 else None)


async def choose_page(
    db: AsyncSession,
    meta: MetaClient | None,
    insta: InstagramClient | None,
    brand_id: uuid.UUID,
    page_id: str,
) -> SocialStatus:
    meta = _require(meta)
    account = await get_account(db, brand_id)
    if account is None or not account.user_token:
        raise SocialError("Aucun compte relié pour cette marque.", status_code=409)
    pages = await meta.pages(decrypt(account.user_token))
    page = next((item for item in pages if item.id == page_id), None)
    if page is None:
        raise SocialError("Cette Page n'est pas dans la liste autorisée.", status_code=404)
    _select(account, page)
    await db.commit()
    return _status(meta, insta, account)


async def disconnect(
    db: AsyncSession, meta: MetaClient | None, brand_id: uuid.UUID, network: str | None = None
) -> None:
    """Délie un réseau, ou les deux. Côté Facebook, les autorisations données à
    l'application sont retirées ; côté Instagram, le jeton est oublié ici."""
    account = await get_account(db, brand_id)
    if account is None:
        return
    if network in (None, "facebook") and account.user_token:
        if meta is not None:
            with contextlib.suppress(SocialError):  # liaison illisible : on l'oublie quand même
                await meta.revoke(decrypt(account.user_token))
        account.user_token = account.token_expires_at = None
        account.page_id = account.page_name = account.page_token = None
        account.instagram_id = account.instagram_username = None
    if network in (None, "instagram"):
        account.ig_user_id = account.ig_username = None
        account.ig_token = account.ig_token_expires_at = None
    if not account.user_token and not account.ig_token:
        await db.delete(account)
    await db.commit()


async def _instagram_token(
    db: AsyncSession, insta: InstagramClient, account: SocialAccount
) -> str:
    """Jeton Instagram en clair, prolongé de 60 jours quand l'échéance approche."""
    token = decrypt(account.ig_token)
    expires = account.ig_token_expires_at
    if expires and expires - datetime.now(UTC) < REFRESH_BEFORE:
        try:
            token, expires_in = await insta.refresh(token)
        except SocialError:
            return token  # la publication dira elle-même si le jeton n'est plus valable
        account.ig_token = encrypt(token)
        account.ig_token_expires_at = _expiry(expires_in)
        await db.flush()
    return token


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
    meta: MetaClient | None,
    insta: InstagramClient | None,
    content: Content,
    brief: Brief,
    read: ContentRead,
    *,
    confirm_warnings: bool,
    image_created_at: datetime | None = None,
    confirm_outdated_image: bool = False,
) -> Publication:
    platform = content.platform
    if platform not in PUBLISHABLE:
        raise SocialError(
            "La publication directe existe pour Facebook et Instagram seulement.", status_code=422
        )
    if (read.version.fact_checks or read.version.warnings) and not confirm_warnings:
        raise WarningsNotConfirmedError
    if meta is None and insta is None:
        _require(None, NOT_CONFIGURED if platform == "facebook" else INSTAGRAM_NOT_CONFIGURED)
    account = await get_account(db, brief.brand_id)
    status = _status(meta, insta, account)
    state = getattr(status, platform)
    if not state.available:
        raise SocialError(state.reason or "Publication impossible.", status_code=409)

    image = (
        await db.execute(select(ContentImage).where(ContentImage.content_id == content.id))
    ).scalar_one_or_none()
    if platform == "instagram" and image is None:
        raise SocialError(
            "Instagram exige une image : créez d'abord l'image de ce contenu.", status_code=409
        )
    if image_created_at is not None and (image is None or image.created_at != image_created_at):
        raise SocialError("Le visuel a changé. Vérifiez-le avant de publier.", status_code=409)
    if image is not None and image.version_id != read.version.id and not confirm_outdated_image:
        raise SocialError(
            "Ce visuel correspond à une ancienne version. Refaites-le ou confirmez son usage.",
            status_code=409,
        )
    text = caption(read)
    publication = Publication(
        content_id=content.id, version_id=read.version.id, platform=platform, status="failed"
    )
    try:
        if platform == "facebook":
            done = await meta.publish_facebook(
                account.page_id, decrypt(account.page_token), text,
                image.data if image else None,
            )  # fmt: skip
        elif status.instagram_connected:
            token = await _instagram_token(db, insta, account)
            done = await insta.publish(account.ig_user_id, token, text, image_link(image))
        else:
            done = await meta.publish_instagram(
                account.instagram_id, decrypt(account.page_token), text, image_link(image)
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


