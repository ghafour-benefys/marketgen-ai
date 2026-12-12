"""Logique métier des marques, audiences et produits."""

import json
import uuid
from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gateway import AIGateway, run_with_timeout
from app.core.database import DbSession
from app.modules.auth.service import CurrentUser
from app.modules.brands.models import Audience, Brand, Product
from app.modules.brands.schemas import (
    AudienceCreate,
    AudienceUpdate,
    BrandBrief,
    BrandCreate,
    BrandUpdate,
    ProductCreate,
    ProductUpdate,
)


class InvalidAgeRangeError(Exception):
    pass


def _apply_changes(instance: Any, changes: dict[str, Any], *, nullable: set[str]) -> None:
    """Applique un PATCH : un `null` n'est accepté que sur les champs nullables."""
    for field, value in changes.items():
        if value is None and field not in nullable:
            continue
        setattr(instance, field, value)


# --------------------------------------------------------------------------- #
# Marques
# --------------------------------------------------------------------------- #
async def list_brands(db: AsyncSession, owner_id: uuid.UUID) -> list[Brand]:
    result = await db.execute(
        select(Brand).where(Brand.owner_id == owner_id).order_by(Brand.created_at, Brand.name)
    )
    return list(result.scalars())


async def get_brand(db: AsyncSession, brand_id: uuid.UUID, owner_id: uuid.UUID) -> Brand | None:
    result = await db.execute(select(Brand).where(Brand.id == brand_id, Brand.owner_id == owner_id))
    return result.scalar_one_or_none()


async def create_brand(db: AsyncSession, owner_id: uuid.UUID, payload: BrandCreate) -> Brand:
    data = payload.model_dump(mode="json", exclude={"audiences"})
    brand = Brand(owner_id=owner_id, **data)
    db.add(brand)
    await db.flush()
    for audience in payload.audiences:
        db.add(Audience(brand_id=brand.id, **audience.model_dump()))
    await db.commit()
    await db.refresh(brand)
    return brand


async def update_brand(db: AsyncSession, brand: Brand, payload: BrandUpdate) -> Brand:
    changes = payload.model_dump(mode="json", exclude_unset=True)
    _apply_changes(brand, changes, nullable={"brand_brief"})
    await db.commit()
    await db.refresh(brand)
    return brand


async def delete_brand(db: AsyncSession, brand: Brand) -> None:
    await db.delete(brand)
    await db.commit()


async def get_stats(db: AsyncSession, owner_id: uuid.UUID) -> dict[str, int]:
    """Compteurs propres à ce module (le router y ajoute ceux du module content)."""
    owned = Brand.owner_id == owner_id

    async def count(statement) -> int:
        return (await db.execute(statement)).scalar_one()

    return {
        "brands": await count(select(func.count(Brand.id)).where(owned)),
        "products": await count(select(func.count(Product.id)).join(Brand).where(owned)),
        "audiences": await count(select(func.count(Audience.id)).join(Brand).where(owned)),
    }


async def get_current_brand(brand_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Brand:
    """Marque du chemin, à condition qu'elle appartienne à l'utilisateur courant.

    Répond 404 (et non 403) pour ne pas révéler l'existence des marques d'autrui.
    """
    brand = await get_brand(db, brand_id, user.id)
    if brand is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Marque introuvable.")
    return brand


CurrentBrand = Annotated[Brand, Depends(get_current_brand)]


# --------------------------------------------------------------------------- #
# M1 — analyse du profil de marque
# --------------------------------------------------------------------------- #
def brand_profile(brand: Brand) -> dict[str, Any]:
    """Profil saisi par l'utilisateur, sous forme de données simples pour les prompts."""
    guidelines = brand.brand_guidelines or {}
    return {
        "name": brand.name,
        "sector": brand.sector,
        "description": brand.description,
        "tone": str(brand.tone),
        "languages": list(brand.languages),
        "objectives": list(brand.objectives),
        "words_to_use": list(guidelines.get("words_to_use", [])),
        "words_to_avoid": list(guidelines.get("words_to_avoid", [])),
    }


def audience_profile(audience: Audience) -> dict[str, Any]:
    return {
        "label": audience.label,
        "age_min": audience.age_min,
        "age_max": audience.age_max,
        "interests": list(audience.interests),
        "needs": list(audience.needs),
    }


def product_profile(product: Product) -> dict[str, Any]:
    return {
        "name": product.name,
        "description": product.description,
        "benefits": list(product.benefits),
        "ingredients": list(product.ingredients),
        "sales_points": list(product.sales_points),
        "price": None if product.price is None else str(product.price),
    }


def stored_brand_brief(brand: Brand) -> dict[str, Any] | None:
    """Brand Brief enregistré (JSON dans brands.brand_brief), s'il existe et est lisible."""
    if not brand.brand_brief:
        return None
    try:
        return BrandBrief.model_validate(json.loads(brand.brand_brief)).model_dump()
    except ValueError:
        return None


async def analyze_brand(
    db: AsyncSession, gateway: AIGateway, brand: Brand, user_id: uuid.UUID
) -> BrandBrief:
    context = {
        "brand": brand_profile(brand),
        "audiences": [audience_profile(item) for item in await list_audiences(db, brand.id)],
        "products": [product_profile(item) for item in await list_products(db, brand.id)],
    }
    await db.commit()  # libère la connexion pendant l'appel au modèle

    result = await run_with_timeout(
        gateway.run("brand_brief", "brand_brief.v1.j2", context, BrandBrief, user_id)
    )
    brand.brand_brief = result.output.model_dump_json()
    await db.commit()
    return result.output


# --------------------------------------------------------------------------- #
# Audiences
# --------------------------------------------------------------------------- #
async def list_audiences(db: AsyncSession, brand_id: uuid.UUID) -> list[Audience]:
    result = await db.execute(
        select(Audience).where(Audience.brand_id == brand_id).order_by(Audience.label)
    )
    return list(result.scalars())


async def get_audience(
    db: AsyncSession, brand_id: uuid.UUID, audience_id: uuid.UUID
) -> Audience | None:
    result = await db.execute(
        select(Audience).where(Audience.id == audience_id, Audience.brand_id == brand_id)
    )
    return result.scalar_one_or_none()


async def create_audience(
    db: AsyncSession, brand_id: uuid.UUID, payload: AudienceCreate
) -> Audience:
    audience = Audience(brand_id=brand_id, **payload.model_dump())
    db.add(audience)
    await db.commit()
    await db.refresh(audience)
    return audience


async def update_audience(
    db: AsyncSession, audience: Audience, payload: AudienceUpdate
) -> Audience:
    _apply_changes(audience, payload.model_dump(exclude_unset=True), nullable=set())
    if audience.age_min > audience.age_max:
        await db.rollback()
        raise InvalidAgeRangeError
    await db.commit()
    await db.refresh(audience)
    return audience


async def delete_audience(db: AsyncSession, audience: Audience) -> None:
    await db.delete(audience)
    await db.commit()


# --------------------------------------------------------------------------- #
# Produits
# --------------------------------------------------------------------------- #
async def list_products(db: AsyncSession, brand_id: uuid.UUID) -> list[Product]:
    result = await db.execute(
        select(Product).where(Product.brand_id == brand_id).order_by(Product.name)
    )
    return list(result.scalars())


async def get_product(
    db: AsyncSession, brand_id: uuid.UUID, product_id: uuid.UUID
) -> Product | None:
    result = await db.execute(
        select(Product).where(Product.id == product_id, Product.brand_id == brand_id)
    )
    return result.scalar_one_or_none()


async def create_product(db: AsyncSession, brand_id: uuid.UUID, payload: ProductCreate) -> Product:
    product = Product(brand_id=brand_id, **payload.model_dump())
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return product


async def update_product(db: AsyncSession, product: Product, payload: ProductUpdate) -> Product:
    _apply_changes(product, payload.model_dump(exclude_unset=True), nullable={"price"})
    await db.commit()
    await db.refresh(product)
    return product


async def delete_product(db: AsyncSession, product: Product) -> None:
    await db.delete(product)
    await db.commit()
