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

Platform = Literal["instagram", "facebook", "pinterest", "tiktok", "linkedin", "x", "email"]
# Ton choisi pour une génération ; absent, c'est le ton de la marque qui s'applique.
BriefTone = Literal["professionnel", "amical", "fun", "vendeur"]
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


def _clean_keywords(values: list[str]) -> list[str]:
    """Mots-clés de recherche : espaces conservés, sans # ni doublon ni entrée vide."""
    cleaned: dict[str, str] = {}
    for value in values:
        keyword = " ".join(str(value).replace("#", " ").split())
        if keyword:
            cleaned.setdefault(keyword.lower(), keyword)
    return list(cleaned.values())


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
    pin_title: str | None = None
    keywords: list[str] = []

    _hashtags = field_validator("hashtags")(_clean_hashtags)
    _keywords = field_validator("keywords")(_clean_keywords)

    @field_validator("hook", "body", "cta", "email_subject", "email_preview", "pin_title")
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
            if platform == "pinterest" and not (variant.pin_title and variant.keywords):
                raise ValueError("pin_title et keywords sont obligatoires pour Pinterest")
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
    tone: BriefTone | None = None
    topic: str | None = Field(default=None, max_length=300)
    extra_instructions: str | None = Field(default=None, max_length=2000)

    @field_validator("platforms")
    @classmethod
    def _dedupe(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))

    @field_validator("topic", "extra_instructions")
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
    tone: str | None
    topic: str | None
    extra_instructions: str | None


# --------------------------------------------------------------------------- #
# Contenus et versions
# --------------------------------------------------------------------------- #
class FactCheckRead(BaseModel):
    """Affirmations à vérifier : absentes de la fiche produit et du profil de marque."""

    category: str
    label: str
    terms: list[str]


class KeywordSet(BaseModel):
    """Sortie du modèle pour les mots-clés et hashtags d'une publication (M4)."""

    keywords: list[str] = Field(min_length=1)
    hashtags_general: list[str] = []
    hashtags_niche: list[str] = []
    hashtags_brand: list[str] = []

    _keywords = field_validator("keywords")(_clean_keywords)
    _hashtags = field_validator("hashtags_general", "hashtags_niche", "hashtags_brand")(
        _clean_hashtags
    )

    @model_validator(mode="after")
    def _has_hashtags(self) -> Self:
        if not (self.hashtags_general or self.hashtags_niche or self.hashtags_brand):
            raise ValueError("au moins un hashtag est attendu")
        return self


class SuggestionsRead(BaseModel):
    """Mots-clés et hashtags proposés pour une version, classés par famille."""

    keywords: list[str]
    hashtags_general: list[str]
    hashtags_niche: list[str]
    hashtags_brand: list[str]
    fact_checks: list[FactCheckRead] = []


class QualityCriterionRead(BaseModel):
    key: str
    label: str
    score: float = Field(ge=0)
    max: int = Field(gt=0)
    rule_fraction: float = Field(ge=0, le=1)
    rule_comment: str
    ai_grade: int | None = Field(default=None, ge=0, le=4)
    ai_comment: str | None = None


class RecommendationRead(BaseModel):
    category: str
    severity: Literal["high", "medium"]
    message: str
    applied: bool = False


class OptimizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Sans sélection explicite, toutes les recommandations en attente sont retenues.
    categories: list[str] | None = Field(default=None, min_length=1, max_length=6)

    @field_validator("categories")
    @classmethod
    def _unique(cls, categories: list[str] | None) -> list[str] | None:
        if categories and len(set(categories)) != len(categories):
            raise ValueError("Choisissez chaque critère une seule fois.")
        return categories


class QualityScoreRead(BaseModel):
    total: float = Field(ge=0, le=100)
    rubric_version: str
    method: Literal["rules", "hybrid"]
    criteria: list[QualityCriterionRead]
    recommendations: list[RecommendationRead] = Field(default_factory=list)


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
    pin_title: str | None = None
    keywords: list[str] = []
    source: str
    created_at: datetime
    # Dépassements de longueur restants par rapport à platform_rules.yaml.
    warnings: list[str] = []
    # « À vérifier avant publication » : ingrédients, lieux de vente, chiffres, promesses…
    # relevés dans le texte et introuvables dans les données saisies.
    fact_checks: list[FactCheckRead] = []
    # Mots-clés et hashtags proposés pour cette version (M4), s'ils ont été demandés.
    suggestions: SuggestionsRead | None = None
    # M5. Les anciennes versions peuvent ne pas encore avoir de note.
    quality_score: QualityScoreRead | None = None
    # Compteur de caractères : longueur, limite du réseau, et ce qui est compté
    # (« body » : le corps ; « post » : la publication entière, pour X).
    char_count: int = 0
    char_limit: int = 0
    char_scope: str = "body"


class ImageCreate(BaseModel):
    # "auto" : fond d'ambiance par IA si un service est configuré, sinon dégradé de marque.
    background: Literal["auto", "template"] = "auto"


class ImageRead(BaseModel):
    content_id: uuid.UUID
    version_id: uuid.UUID | None
    width: int
    height: int
    background: str
    provider: str | None
    model: str | None
    created_at: datetime
    # Message à afficher (ex. fond IA indisponible, dégradé utilisé à la place).
    note: str | None = None
    # La version courante du texte a changé depuis la création de l'image.
    outdated: bool = False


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
    has_image: bool = False


class ContentUpdate(BaseModel):
    """Édition manuelle : les champs absents reprennent la version courante."""

    hook: str | None = Field(default=None, min_length=1)
    body: str | None = Field(default=None, min_length=1)
    cta: str | None = Field(default=None, min_length=1)
    hashtags: list[str] | None = None
    email_subject: str | None = None
    email_preview: str | None = None
    video_script: list[str] | None = None
    pin_title: str | None = None
    keywords: list[str] | None = None

    @field_validator("hashtags")
    @classmethod
    def _hashtags(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _clean_hashtags(values)

    @field_validator("keywords")
    @classmethod
    def _keywords(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _clean_keywords(values)

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Aucune modification fournie.")
        return self
