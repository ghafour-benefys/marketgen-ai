import uuid

from fastapi import APIRouter, HTTPException, Response, status

from app.ai.gateway import Gateway
from app.ai.quota import AIQuota
from app.core.database import DbSession
from app.modules.auth.service import CurrentUser
from app.modules.brands import service
from app.modules.brands.models import Audience, Product
from app.modules.brands.schemas import (
    AudienceCreate,
    AudienceRead,
    AudienceUpdate,
    BrandBrief,
    BrandCreate,
    BrandRead,
    BrandStats,
    BrandUpdate,
    ProductCreate,
    ProductRead,
    ProductUpdate,
)
from app.modules.brands.service import CurrentBrand
from app.modules.content import service as content_service

router = APIRouter(prefix="/brands", tags=["brands"])

NO_CONTENT = Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- #
# Marques
# --------------------------------------------------------------------------- #
@router.get("", response_model=list[BrandRead])
async def list_brands(user: CurrentUser, db: DbSession):
    return await service.list_brands(db, user.id)


@router.post("", response_model=BrandRead, status_code=status.HTTP_201_CREATED)
async def create_brand(payload: BrandCreate, user: CurrentUser, db: DbSession):
    return await service.create_brand(db, user.id, payload)


# Déclarée avant /{brand_id} pour ne pas être interprétée comme un identifiant.
@router.get("/stats", response_model=BrandStats)
async def get_stats(user: CurrentUser, db: DbSession):
    brand_counts = await service.get_stats(db, user.id)
    content_counts = await content_service.count_for_owner(db, user.id)
    return BrandStats(**brand_counts, **content_counts)


@router.get("/{brand_id}", response_model=BrandRead)
async def get_brand(brand: CurrentBrand):
    return brand


@router.patch("/{brand_id}", response_model=BrandRead)
async def update_brand(payload: BrandUpdate, brand: CurrentBrand, db: DbSession):
    return await service.update_brand(db, brand, payload)


@router.post("/{brand_id}/analyze", response_model=BrandBrief, dependencies=[AIQuota])
async def analyze_brand(brand: CurrentBrand, user: CurrentUser, db: DbSession, gateway: Gateway):
    """M1 — le modèle produit le Brand Brief et l'enregistre dans brands.brand_brief."""
    return await service.analyze_brand(db, gateway, brand, user.id)


@router.delete("/{brand_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brand(brand: CurrentBrand, db: DbSession) -> Response:
    await service.delete_brand(db, brand)
    return NO_CONTENT


# --------------------------------------------------------------------------- #
# Audiences
# --------------------------------------------------------------------------- #
async def _audience_or_404(db: DbSession, brand: CurrentBrand, audience_id: uuid.UUID) -> Audience:
    audience = await service.get_audience(db, brand.id, audience_id)
    if audience is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audience introuvable.")
    return audience


@router.get("/{brand_id}/audiences", response_model=list[AudienceRead])
async def list_audiences(brand: CurrentBrand, db: DbSession):
    return await service.list_audiences(db, brand.id)


@router.post(
    "/{brand_id}/audiences", response_model=AudienceRead, status_code=status.HTTP_201_CREATED
)
async def create_audience(payload: AudienceCreate, brand: CurrentBrand, db: DbSession):
    return await service.create_audience(db, brand.id, payload)


@router.get("/{brand_id}/audiences/{audience_id}", response_model=AudienceRead)
async def get_audience(audience_id: uuid.UUID, brand: CurrentBrand, db: DbSession):
    return await _audience_or_404(db, brand, audience_id)


@router.patch("/{brand_id}/audiences/{audience_id}", response_model=AudienceRead)
async def update_audience(
    audience_id: uuid.UUID, payload: AudienceUpdate, brand: CurrentBrand, db: DbSession
):
    audience = await _audience_or_404(db, brand, audience_id)
    try:
        return await service.update_audience(db, audience, payload)
    except service.InvalidAgeRangeError as exc:
        raise HTTPException(
            status_code=422,
            detail="L'âge minimum doit être inférieur ou égal à l'âge maximum.",
        ) from exc


@router.delete("/{brand_id}/audiences/{audience_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_audience(audience_id: uuid.UUID, brand: CurrentBrand, db: DbSession) -> Response:
    await service.delete_audience(db, await _audience_or_404(db, brand, audience_id))
    return NO_CONTENT


# --------------------------------------------------------------------------- #
# Produits
# --------------------------------------------------------------------------- #
async def _product_or_404(db: DbSession, brand: CurrentBrand, product_id: uuid.UUID) -> Product:
    product = await service.get_product(db, brand.id, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produit introuvable.")
    return product


@router.get("/{brand_id}/products", response_model=list[ProductRead])
async def list_products(brand: CurrentBrand, db: DbSession):
    return await service.list_products(db, brand.id)


@router.post(
    "/{brand_id}/products", response_model=ProductRead, status_code=status.HTTP_201_CREATED
)
async def create_product(payload: ProductCreate, brand: CurrentBrand, db: DbSession):
    return await service.create_product(db, brand.id, payload)


@router.get("/{brand_id}/products/{product_id}", response_model=ProductRead)
async def get_product(product_id: uuid.UUID, brand: CurrentBrand, db: DbSession):
    return await _product_or_404(db, brand, product_id)


@router.patch("/{brand_id}/products/{product_id}", response_model=ProductRead)
async def update_product(
    product_id: uuid.UUID, payload: ProductUpdate, brand: CurrentBrand, db: DbSession
):
    product = await _product_or_404(db, brand, product_id)
    return await service.update_product(db, product, payload)


@router.delete("/{brand_id}/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(product_id: uuid.UUID, brand: CurrentBrand, db: DbSession) -> Response:
    await service.delete_product(db, await _product_or_404(db, brand, product_id))
    return NO_CONTENT
