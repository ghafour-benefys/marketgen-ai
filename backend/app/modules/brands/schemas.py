import uuid
from datetime import datetime
from decimal import Decimal
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.enums import Language, Objective, Tone

AGE_MIN, AGE_MAX = 13, 100


def _clean_list(values: list[str]) -> list[str]:
    """Supprime les entrées vides et les doublons en conservant l'ordre."""
    seen: dict[str, None] = {}
    for value in values:
        value = value.strip()
        if value:
            seen.setdefault(value)
    return list(seen)


def _dedupe(values: list) -> list:
    return list(dict.fromkeys(values))


# --------------------------------------------------------------------------- #
# Audiences
# --------------------------------------------------------------------------- #
class AudienceBase(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    age_min: int = Field(default=18, ge=AGE_MIN, le=AGE_MAX)
    age_max: int = Field(default=65, ge=AGE_MIN, le=AGE_MAX)
    interests: list[str] = Field(default_factory=list)
    needs: list[str] = Field(default_factory=list)

    _clean = field_validator("interests", "needs")(_clean_list)


class AudienceCreate(AudienceBase):
    @model_validator(mode="after")
    def _check_ages(self) -> Self:
        if self.age_min > self.age_max:
            raise ValueError("L'âge minimum doit être inférieur ou égal à l'âge maximum.")
        return self


class AudienceUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    age_min: int | None = Field(default=None, ge=AGE_MIN, le=AGE_MAX)
    age_max: int | None = Field(default=None, ge=AGE_MIN, le=AGE_MAX)
    interests: list[str] | None = None
    needs: list[str] | None = None


class AudienceRead(AudienceBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    brand_id: uuid.UUID


# --------------------------------------------------------------------------- #
# Produits
# --------------------------------------------------------------------------- #
class ProductBase(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    benefits: list[str] = Field(default_factory=list)
    ingredients: list[str] = Field(default_factory=list)
    sales_points: list[str] = Field(default_factory=list)
    price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)

    _clean = field_validator("benefits", "ingredients", "sales_points")(_clean_list)


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    benefits: list[str] | None = None
    ingredients: list[str] | None = None
    sales_points: list[str] | None = None
    price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class ProductRead(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    brand_id: uuid.UUID


# --------------------------------------------------------------------------- #
# Marques
# --------------------------------------------------------------------------- #
class BrandGuidelines(BaseModel):
    """Charte de marque stockée en JSONB (extensible)."""

    model_config = ConfigDict(extra="allow")

    colors: dict[str, str] = Field(default_factory=dict)
    words_to_use: list[str] = Field(default_factory=list)
    words_to_avoid: list[str] = Field(default_factory=list)

    _clean = field_validator("words_to_use", "words_to_avoid")(_clean_list)


class BrandBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    sector: str = Field(default="", max_length=120)
    description: str = ""
    tone: Tone
    languages: list[Language] = Field(min_length=1)
    objectives: list[Objective] = Field(default_factory=list)
    brand_guidelines: BrandGuidelines = Field(default_factory=BrandGuidelines)
    brand_brief: str | None = None

    _dedupe = field_validator("languages", "objectives")(_dedupe)


class BrandCreate(BrandBase):
    # Audiences créées en même temps que la marque (assistant de création).
    audiences: list[AudienceCreate] = Field(default_factory=list)


class BrandUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    sector: str | None = Field(default=None, max_length=120)
    description: str | None = None
    tone: Tone | None = None
    languages: list[Language] | None = Field(default=None, min_length=1)
    objectives: list[Objective] | None = None
    brand_guidelines: BrandGuidelines | None = None
    brand_brief: str | None = None

    _dedupe = field_validator("languages", "objectives")(_dedupe)


class BrandRead(BrandBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime


class ContentStrategy(BaseModel):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    example_topics: list[str] = Field(min_length=1)


class BrandBrief(BaseModel):
    """Analyse du profil produite par le modèle (M1), stockée dans brands.brand_brief."""

    style_summary: str = Field(min_length=1)
    tone_guidelines: list[str] = Field(min_length=1)
    vocabulary_to_use: list[str] = Field(default_factory=list)
    vocabulary_to_avoid: list[str] = Field(default_factory=list)
    content_strategies: list[ContentStrategy] = Field(min_length=3, max_length=3)


class BrandStats(BaseModel):
    brands: int
    products: int
    audiences: int
    contents: int
    scheduled_posts: int
