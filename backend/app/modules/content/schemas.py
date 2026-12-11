import uuid
from datetime import datetime
from typing import Literal, Self, get_args

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.core.enums import Language, Objective

Platform = Literal["instagram", "facebook", "linkedin", "tiktok", "email"]
VariantType = Literal["emotional", "informative", "promotional"]
ContentType = Literal[
    "post_social",
    "product_description",
    "slogan",
    "sponsored_ad",
    "video_script",
    "promo_email",
    "linkedin_post",
    "cta",
]
VARIANT_TYPES: tuple[str, ...] = get_args(VariantType)


def _clean_hashtags(values: list[str]) -> list[str]:
    """« #Soin Visage » -> « SoinVisage » ; sans doublon ni entrée vide."""
    cleaned: dict[str, None] = {}
    for value in values:
        tag = "".join(str(value).replace("#", " ").split())
        if tag:
            cleaned.setdefault(tag)
    return list(cleaned)


# --------------------------------------------------------------------------- #
# Sortie du modèle
# --------------------------------------------------------------------------- #
class GeneratedVariant(BaseModel):
    platform: Platform
    variant_type: VariantType
    hook: str = Field(min_length=1)
    body: str = Field(min_length=1)
    cta: str = Field(min_length=1)
    hashtags: list[str] = []
    email_subject: str | None = None
    email_preview: str | None = None
    video_script: list[str] | None = None

    _hashtags = field_validator("hashtags")(_clean_hashtags)

    @field_validator("hook", "body", "cta", "email_subject", "email_preview")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class GeneratedBatch(BaseModel):
    """Réponse attendue pour une plateforme. Le contexte de validation
    ({"platform": ..., "variant_types": [...]}) fixe ce qui était demandé."""

    variants: list[GeneratedVariant]

    @model_validator(mode="after")
    def _matches_request(self, info: ValidationInfo) -> Self:
        context = info.context or {}
        expected = list(context.get("variant_types") or VARIANT_TYPES)
        received = [variant.variant_type for variant in self.variants]
        if sorted(received) != sorted(expected):
            raise ValueError(
                f"variantes attendues : {', '.join(expected)} ; reçues : {', '.join(received)}"
            )
        platform = context.get("platform")
        for variant in self.variants:
            if platform == "email" and not (variant.email_subject and variant.email_preview):
                raise ValueError("email_subject et email_preview sont obligatoires pour un e-mail")
            if platform == "tiktok" and not variant.video_script:
                raise ValueError("video_script (liste de scènes) est obligatoire pour TikTok")
        return self


# --------------------------------------------------------------------------- #
# Briefs
# --------------------------------------------------------------------------- #
class BriefCreate(BaseModel):
    product_id: uuid.UUID | None = None
    audience_id: uuid.UUID | None = None
    objective: Objective
    platforms: list[Platform] = Field(min_length=1)
    language: Language
    content_type: ContentType = "post_social"
    extra_instructions: str | None = Field(default=None, max_length=2000)

    @field_validator("platforms")
    @classmethod
    def _dedupe(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))

    @field_validator("extra_instructions")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class BriefRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    brand_id: uuid.UUID
    product_id: uuid.UUID | None
    audience_id: uuid.UUID | None
    objective: Objective
    platforms: list[str]
    language: str
    content_type: str
    extra_instructions: str | None


# --------------------------------------------------------------------------- #
# Contenus et versions
# --------------------------------------------------------------------------- #
class VersionRead(BaseModel):
    id: uuid.UUID
    version_no: int
    hook: str
    body: str
    cta: str
    hashtags: list[str]
    email_subject: str | None = None
    email_preview: str | None = None
    video_script: list[str] | None = None
    source: str
    created_at: datetime
    # Dépassements de longueur restants par rapport à platform_rules.yaml.
    warnings: list[str] = []


class ContentRead(BaseModel):
    id: uuid.UUID
    brief_id: uuid.UUID
    brand_id: uuid.UUID
    platform: str
    content_type: str
    variant_type: str | None
    language: str
    title: str
    created_at: datetime
    version_count: int
    version: VersionRead  # version courante


class ContentUpdate(BaseModel):
    """Édition manuelle : les champs absents reprennent la version courante."""

    hook: str | None = Field(default=None, min_length=1)
    body: str | None = Field(default=None, min_length=1)
    cta: str | None = Field(default=None, min_length=1)
    hashtags: list[str] | None = None
    email_subject: str | None = None
    email_preview: str | None = None
    video_script: list[str] | None = None

    @field_validator("hashtags")
    @classmethod
    def _hashtags(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _clean_hashtags(values)

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Aucune modification fournie.")
        return self
