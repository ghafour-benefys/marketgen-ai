"""Visuel d'un contenu : création, remplacement et lecture."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.errors import AIError
from app.ai.images import (
    BackgroundResult,
    CloudflareImageProvider,
    background_prompt,
    get_image_provider,
    render_post_image,
    size_for,
)
from app.core.planned_models import LlmCall
from app.modules.brands.models import Product
from app.modules.content.models import Brief, Content, ContentImage, ContentVersion
from app.modules.content.schemas import ImageRead

logger = logging.getLogger(__name__)

ImageProvider = Annotated[CloudflareImageProvider | None, Depends(get_image_provider)]

NOTE_NO_PROVIDER = (
    "Image créée avec le fond aux couleurs de la marque. Pour un fond d'ambiance généré par "
    "IA, renseignez le compte Cloudflare dans .env."
)
NOTE_PROVIDER_FAILED = (
    "Le fond d'ambiance par IA est indisponible pour le moment ({reason}) : le fond aux "
    "couleurs de la marque a été utilisé."
)
NOTE_AI = (
    "Le fond est une image d'ambiance générée par IA : ce n'est pas une photo de votre "
    "produit. Vérifiez qu'elle ne le représente pas de façon trompeuse."
)


async def get_image(db: AsyncSession, content_id: uuid.UUID) -> ContentImage | None:
    rows = await db.execute(select(ContentImage).where(ContentImage.content_id == content_id))
    return rows.scalar_one_or_none()


async def load_images(db: AsyncSession, content_ids: list[uuid.UUID]) -> dict[uuid.UUID, bytes]:
    """Visuels existants des contenus demandés (pour l'export PDF)."""
    if not content_ids:
        return {}
    rows = await db.execute(
        select(ContentImage.content_id, ContentImage.data).where(
            ContentImage.content_id.in_(content_ids)
        )
    )
    return {content_id: data for content_id, data in rows.all()}


def image_read(image: ContentImage, content: Content, note: str | None = None) -> ImageRead:
    return ImageRead(
        content_id=image.content_id,
        version_id=image.version_id,
        width=image.width,
        height=image.height,
        background=image.background,
        provider=image.provider,
        model=image.model,
        created_at=image.created_at,
        note=note,
        outdated=image.version_id != content.current_version_id,
    )


async def _ai_background(
    db: AsyncSession,
    provider: CloudflareImageProvider,
    brief: Brief,
    brand,
    user_id: uuid.UUID,
) -> BackgroundResult:
    product = await db.get(Product, brief.product_id) if brief.product_id else None
    prompt = background_prompt(
        brand.sector or "",
        product.name if product else brand.name,
        (product.description if product else brand.description) or "",
    )
    started = asyncio.get_running_loop().time()
    result = await provider.generate(prompt)
    # Journalisé comme les appels au modèle de texte : compte dans la limite quotidienne.
    db.add(
        LlmCall(
            user_id=user_id,
            task="post_image",
            provider=result.provider,
            model=result.model,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=round((asyncio.get_running_loop().time() - started) * 1000),
            cost=0,
        )
    )
    return result


async def create_image(
    db: AsyncSession,
    content: Content,
    brief: Brief,
    brand,
    user_id: uuid.UUID,
    mode: Literal["auto", "template"],
    provider: CloudflareImageProvider | None,
) -> ImageRead:
    version = await db.get(ContentVersion, content.current_version_id)
    background: BackgroundResult | None = None
    note: str | None = None
    if mode == "auto":
        if provider is None:
            note = NOTE_NO_PROVIDER
        else:
            try:
                background = await _ai_background(db, provider, brief, brand, user_id)
                note = NOTE_AI
            except AIError as error:
                logger.warning("Fond d'image par IA en échec : %s", error.message)
                note = NOTE_PROVIDER_FAILED.format(reason=error.message.rstrip("."))

    width, height = size_for(content.platform)
    # Le dessin est du calcul pur : hors de la boucle d'événements.
    data = await asyncio.to_thread(
        render_post_image,
        hook=version.hook or content.title,
        cta=version.cta,
        brand_name=brand.name,
        platform=content.platform,
        background=background.data if background else None,
    )

    image = await get_image(db, content.id)
    if image is None:
        image = ContentImage(content_id=content.id)
        db.add(image)
    image.version_id = version.id
    image.width, image.height = width, height
    image.background = "ai" if background else "template"
    image.provider = background.provider if background else None
    image.model = background.model if background else None
    image.data = data
    image.created_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(image)
    return image_read(image, content, note)
