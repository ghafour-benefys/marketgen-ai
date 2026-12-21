"""Briefs, génération de contenu (M2/M3), versions et bibliothèque."""

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import facts
from app.ai.errors import AIError, AIOutputError, AIQuotaError
from app.ai.gateway import AIGateway, run_with_timeout
from app.ai.quota import check_ai_budget, enforce_ai_quota
from app.ai.rules import (
    LengthViolation,
    PlatformRules,
    char_count,
    get_rules,
    length_violations,
    script_problems,
)
from app.core.config import get_settings
from app.core.enums import CalendarStatus
from app.core.planned_models import CalendarEntry
from app.modules.auth.models import User
from app.modules.brands import service as brands_service
from app.modules.brands.models import Brand
from app.modules.content import optimization, quality
from app.modules.content.models import Brief, Content, ContentImage, ContentVersion
from app.modules.content.schemas import (
    VARIANT_TYPES,
    BriefCreate,
    ContentRead,
    ContentUpdate,
    FactCheckRead,
    GeneratedBatch,
    GeneratedVariant,
    KeywordSet,
    QualityScoreRead,
    RecommendationRead,
    SuggestionsRead,
    VersionRead,
)

logger = logging.getLogger(__name__)

GENERATE_TEMPLATE = "generate_post.v1.j2"
SHORTEN_TEMPLATE = "shorten_post.v1.j2"

OBJECTIVE_LABELS = {
    "notoriete": "faire connaître la marque (notoriété)",
    "engagement": "susciter des réactions, commentaires et partages (engagement)",
    "conversion": "augmenter les conversions : achat, inscription ou prise de contact",
    "fidelisation": "fidéliser les clients existants",
}
LANGUAGE_INSTRUCTIONS = {
    "fr": "français",
    "en": "anglais",
    "ar": "arabe standard moderne, en alphabet arabe",
    "darija": "darija marocaine, écrite en alphabet arabe, telle qu'on la parle au quotidien",
}
CONTENT_TYPE_GUIDES = {
    "post_social": "une publication pour le fil d'actualité.",
    "product_description": "une description de produit : ce qu'il est, pour qui, ce qu'il apporte.",
    "slogan": "un slogan : l'accroche porte la formule, le corps l'explique en deux phrases.",
    "sponsored_ad": "une publicité sponsorisée : bénéfice immédiat, preuve, appel à l'action net.",
    "video_script": "un script vidéo : le déroulé prime, le corps résume le propos.",
    "promo_email": "un e-mail promotionnel centré sur une offre ou une nouveauté.",
    "linkedin_post": "une publication LinkedIn à valeur professionnelle.",
    "cta": "un appel à l'action : l'accroche et le corps restent très courts, le cta est central.",
}
TONE_GUIDES = {
    "professionnel": "professionnel — crédible, précis et posé ; vouvoiement, pas de familiarité.",
    "amical": "amical — chaleureux et proche, comme un conseil donné à une connaissance.",
    "fun": "fun — léger, complice et enjoué ; de l'humour sans se moquer du lecteur.",
    "vendeur": "vendeur — orienté offre : bénéfice immédiat, urgence mesurée, incitation nette.",
}
VARIANT_GUIDES = {
    "emotional": "angle émotionnel — une situation vécue, un ressenti, une histoire courte.",
    "informative": "angle informatif — expliquer, apprendre quelque chose d'utile, des faits.",
    "promotional": "angle promotionnel — mettre l'offre et ses bénéfices en avant, inciter à agir.",
}


class NotFoundError(Exception):
    """Ressource absente ou appartenant à un autre utilisateur (-> 404)."""


class StaleVersion(Exception):
    """Le texte ou son évaluation a changé pendant la préparation de la révision."""


# --------------------------------------------------------------------------- #
# Accès et autorisations
# --------------------------------------------------------------------------- #
async def get_owned_brief(db: AsyncSession, brief_id: uuid.UUID, user_id: uuid.UUID):
    """(brief, marque) si le brief appartient à une marque de l'utilisateur."""
    brief = await db.get(Brief, brief_id)
    if brief is None:
        raise NotFoundError
    brand = await brands_service.get_brand(db, brief.brand_id, user_id)
    if brand is None:
        raise NotFoundError
    return brief, brand


async def get_owned_content(db: AsyncSession, content_id: uuid.UUID, user_id: uuid.UUID):
    content = await db.get(Content, content_id)
    if content is None:
        raise NotFoundError
    brief, brand = await get_owned_brief(db, content.brief_id, user_id)
    return content, brief, brand


async def get_owned_version(db: AsyncSession, version_id: uuid.UUID, user_id: uuid.UUID):
    version = await db.get(ContentVersion, version_id)
    if version is None:
        raise NotFoundError
    content, brief, brand = await get_owned_content(db, version.content_id, user_id)
    return version, content, brief, brand


async def count_for_owner(db: AsyncSession, owner_id: uuid.UUID) -> dict[str, int]:
    """Compteurs de l'accueil : contenus générés et publications planifiées."""
    brand_ids = [brand.id for brand in await brands_service.list_brands(db, owner_id)]
    if not brand_ids:
        return {"contents": 0, "scheduled_posts": 0}
    owned = Brief.brand_id.in_(brand_ids)
    contents = select(func.count(Content.id)).join(Brief, Content.brief_id == Brief.id)
    scheduled = (
        select(func.count(CalendarEntry.id))
        .join(Content, CalendarEntry.content_id == Content.id)
        .join(Brief, Content.brief_id == Brief.id)
        .where(CalendarEntry.status == CalendarStatus.scheduled)
    )
    return {
        "contents": (await db.execute(contents.where(owned))).scalar_one(),
        "scheduled_posts": (await db.execute(scheduled.where(owned))).scalar_one(),
    }


# --------------------------------------------------------------------------- #
# Briefs
# --------------------------------------------------------------------------- #
async def create_brief(db: AsyncSession, brand_id: uuid.UUID, payload: BriefCreate) -> Brief:
    """Le produit et l'audience du brief doivent appartenir à la même marque."""
    if payload.product_id and not await brands_service.get_product(
        db, brand_id, payload.product_id
    ):
        raise NotFoundError("Produit introuvable pour cette marque.")
    if payload.audience_id and not await brands_service.get_audience(
        db, brand_id, payload.audience_id
    ):
        raise NotFoundError("Audience introuvable pour cette marque.")

    brief = Brief(brand_id=brand_id, **payload.model_dump(mode="json"))
    db.add(brief)
    await db.commit()
    await db.refresh(brief)
    return brief


# --------------------------------------------------------------------------- #
# Génération (sans base de données : réutilisée par scripts/eval_briefs.py)
# --------------------------------------------------------------------------- #
@dataclass
class PlatformGeneration:
    platform: str
    variants: list[GeneratedVariant]
    llm_call_id: uuid.UUID | None
    repaired: bool = False  # la première réponse n'était pas un JSON valide
    shortened: bool = False  # une version raccourcie a été demandée
    overflow_before: list[LengthViolation] = field(default_factory=list)
    overflow_after: list[LengthViolation] = field(default_factory=list)
    script_regenerated: bool = False  # des mots mélangeaient deux alphabets
    mixed_words_after: list[str] = field(default_factory=list)
    judgments: dict[str, quality.Judgment] = field(default_factory=dict)


def build_context(
    *,
    brand: dict[str, Any],
    brand_brief: dict[str, Any] | None,
    audience: dict[str, Any] | None,
    product: dict[str, Any] | None,
    objective: str,
    content_type: str,
    language: str,
    instructions: str | None,
    tone: str | None = None,
    topic: str | None = None,
) -> dict[str, Any]:
    """Contexte commun à toutes les plateformes d'un brief."""
    return {
        "brand": brand,
        "brand_brief": brand_brief,
        "audience": audience,
        "product": product,
        "objective_label": OBJECTIVE_LABELS[objective],
        "content_type": content_type,
        "content_type_guide": CONTENT_TYPE_GUIDES[content_type],
        "language": language,
        "language_instruction": LANGUAGE_INSTRUCTIONS[language],
        "instructions": instructions,
        "topic": topic,
        "tone_guide": TONE_GUIDES[tone] if tone else None,
        "variant_guides": VARIANT_GUIDES,
    }


def _normalize(
    variants: list[GeneratedVariant], platform: str, rules: PlatformRules, order: list[str]
) -> list[GeneratedVariant]:
    """Plateforme imposée, hashtags et mots-clés plafonnés, variantes dans l'ordre demandé."""
    max_keywords = rules.keywords.max if rules.keywords else 0
    normalized = [
        variant.model_copy(
            update={
                "platform": platform,
                "hashtags": variant.hashtags[: rules.hashtags.max],
                "keywords": variant.keywords[:max_keywords],
            }
        )
        for variant in variants
    ]
    return sorted(normalized, key=lambda variant: order.index(variant.variant_type))


def _violations(variants: list[GeneratedVariant], rules: PlatformRules) -> list[LengthViolation]:
    return [problem for variant in variants for problem in length_violations(variant, rules)]


def _mixed_words(variants: list[GeneratedVariant]) -> dict[str, list[str]]:
    """Variante -> mots mélangeant deux alphabets (variantes fautives uniquement)."""
    found = {variant.variant_type: script_problems(variant) for variant in variants}
    return {variant_type: words for variant_type, words in found.items() if words}


async def generate_for_platform(
    gateway: AIGateway,
    context: dict[str, Any],
    platform: str,
    variant_types: list[str],
    user_id: uuid.UUID | None,
    previous: dict[str, Any] | None = None,
) -> PlatformGeneration:
    """Génère les variantes d'une plateforme, puis régénère une fois celles dont un mot
    mélange deux alphabets (ex. « بريتuel »), quel que soit le fournisseur qui a répondu."""
    generation = await _generate_and_shorten(
        gateway, context, platform, variant_types, user_id, previous
    )
    faulty = _mixed_words(generation.variants)
    if not faulty:
        return generation

    generation.script_regenerated = True
    logger.warning("Alphabets mélangés pour %s (%s) : régénération", platform, faulty)
    try:
        retry = await _generate_and_shorten(
            gateway,
            {**context, "script_problems": sorted({w for words in faulty.values() for w in words})},
            platform,
            list(faulty),
            user_id,
            previous,
        )
    except AIOutputError:
        logger.warning("Régénération inexploitable pour %s : version d'origine gardée", platform)
        retry = None
    if retry is not None:
        replacements = {variant.variant_type: variant for variant in retry.variants}
        still_faulty = _mixed_words(retry.variants)
        generation.variants = [
            # La nouvelle version remplace l'ancienne si elle fait mieux.
            replacements[variant.variant_type]
            if variant.variant_type in replacements
            and len(still_faulty.get(variant.variant_type, [])) < len(faulty[variant.variant_type])
            else variant
            for variant in generation.variants
        ]
        generation.llm_call_id = retry.llm_call_id
        generation.overflow_after = _violations(generation.variants, get_rules(platform))
    generation.mixed_words_after = sorted(
        {word for words in _mixed_words(generation.variants).values() for word in words}
    )
    return generation


async def _generate_and_shorten(
    gateway: AIGateway,
    context: dict[str, Any],
    platform: str,
    variant_types: list[str],
    user_id: uuid.UUID | None,
    previous: dict[str, Any] | None = None,
) -> PlatformGeneration:
    """Un appel au modèle pour une plateforme, puis au plus un appel de raccourcissement."""
    rules = get_rules(platform)
    request = {**context, "platform": platform, "rules": rules, "variant_types": variant_types}
    validation = {"platform": platform, "variant_types": variant_types}

    result = await gateway.run(
        "generate_post",
        GENERATE_TEMPLATE,
        {**request, "previous": previous},
        GeneratedBatch,
        user_id,
        validation_context=validation,
    )
    generation = PlatformGeneration(
        platform=platform,
        variants=_normalize(result.output.variants, platform, rules, variant_types),
        llm_call_id=result.llm_call_id,
        repaired=result.repaired,
    )
    generation.overflow_before = _violations(generation.variants, rules)
    generation.overflow_after = generation.overflow_before
    if not generation.overflow_before:
        return generation

    # Un texte dépasse sa limite : une seule demande de version raccourcie.
    generation.shortened = True
    problems = [
        f"variante {variant.variant_type} : {problem.describe()}"
        for variant in generation.variants
        for problem in length_violations(variant, rules)
    ]
    try:
        shorter = await gateway.run(
            "shorten_post",
            SHORTEN_TEMPLATE,
            {
                **request,
                "problems": problems,
                "variants": [variant.model_dump() for variant in generation.variants],
            },
            GeneratedBatch,
            user_id,
            validation_context=validation,
        )
    except AIOutputError:
        logger.warning(
            "Raccourcissement inexploitable pour %s : version d'origine gardée", platform
        )
        return generation

    generation.variants = _normalize(shorter.output.variants, platform, rules, variant_types)
    generation.llm_call_id = shorter.llm_call_id
    generation.overflow_after = _violations(generation.variants, rules)
    return generation


# --------------------------------------------------------------------------- #
# Lecture
# --------------------------------------------------------------------------- #
@dataclass
class FactSources:
    """Données saisies pour une marque, d'où sort la source de faits de chaque brief."""

    brand: dict[str, Any]
    products: dict[uuid.UUID, dict[str, Any]]
    _cache: dict[tuple, facts.FactSource] = field(default_factory=dict)

    def for_brief(self, brief: Brief) -> facts.FactSource:
        """Fiche du produit du brief ; sans produit précis, toutes les fiches de la marque."""
        typed = "\n".join(filter(None, [brief.topic, brief.extra_instructions]))
        key = (brief.product_id, typed)
        if key not in self._cache:
            product = self.products.get(brief.product_id) if brief.product_id else None
            products = [product] if product else list(self.products.values())
            self._cache[key] = facts.build_source(self.brand, products, typed)
        return self._cache[key]


async def load_fact_sources(db: AsyncSession, brand_id: uuid.UUID) -> FactSources:
    brand = await db.get(Brand, brand_id)
    products = await brands_service.list_products(db, brand_id)
    return FactSources(
        brand=brands_service.brand_profile(brand),
        products={product.id: brands_service.product_profile(product) for product in products},
    )


def _version_read(
    version: ContentVersion,
    platform: str,
    source: facts.FactSource | None = None,
    score: QualityScoreRead | None = None,
) -> VersionRead:
    extras = version.extras or {}
    read = VersionRead(
        id=version.id,
        version_no=version.version_no,
        hook=version.hook,
        body=version.body,
        cta=version.cta or "",
        hashtags=list(version.hashtags or []),
        email_subject=extras.get("email_subject"),
        email_preview=extras.get("email_preview"),
        video_script=extras.get("video_script"),
        pin_title=extras.get("pin_title"),
        keywords=list(version.keywords or []),
        source=version.source,
        created_at=version.created_at,
        quality_score=score,
    )
    rules = get_rules(platform)
    read.warnings = [
        f"Trop long : {problem.describe()}" for problem in length_violations(read, rules)
    ]
    mixed = script_problems(read)
    if mixed:
        read.warnings.append(f"Mots mélangeant deux alphabets : {', '.join(mixed)}")
    read.char_count, read.char_limit, read.char_scope = char_count(read, rules)
    stored = extras.get("suggestions")
    if stored:
        read.suggestions = SuggestionsRead(**stored)
        if source is not None:
            proposed = [*read.suggestions.keywords, *_all_hashtags(read.suggestions)]
            read.suggestions.fact_checks = [
                FactCheckRead(category=check.category, label=check.label, terms=check.terms)
                for check in facts.unsupported_claims(proposed, source)
            ]
    if source is not None:
        texts = [getattr(read, name) for name in facts_fields()]
        texts += [facts.scene_text(scene) for scene in read.video_script or []]
        texts += [*read.hashtags, *read.keywords]
        read.fact_checks = [
            FactCheckRead(category=check.category, label=check.label, terms=check.terms)
            for check in facts.unsupported_claims(texts, source)
        ]
    return read


def _all_hashtags(suggestions: SuggestionsRead | KeywordSet) -> list[str]:
    return [
        *suggestions.hashtags_brand,
        *suggestions.hashtags_niche,
        *suggestions.hashtags_general,
    ]


def facts_fields() -> tuple[str, ...]:
    return ("pin_title", "email_subject", "email_preview", "hook", "body", "cta")


def _content_read(
    content: Content,
    version: ContentVersion,
    brief: Brief,
    version_count: int,
    sources: FactSources,
    has_image: bool = False,
    score: QualityScoreRead | None = None,
) -> ContentRead:
    return ContentRead(
        id=content.id,
        brief_id=brief.id,
        brand_id=brief.brand_id,
        platform=content.platform,
        content_type=content.content_type,
        variant_type=content.variant_type,
        language=brief.language,
        title=content.title,
        created_at=content.created_at,
        version_count=version_count,
        version=_version_read(version, content.platform, sources.for_brief(brief), score),
        has_image=has_image,
    )


async def read_content(db: AsyncSession, content: Content, brief: Brief) -> ContentRead:
    version = await db.get(ContentVersion, content.current_version_id)
    count = await db.execute(
        select(func.count(ContentVersion.id)).where(ContentVersion.content_id == content.id)
    )
    sources = await load_fact_sources(db, brief.brand_id)
    image = await db.execute(
        select(ContentImage.id).where(ContentImage.content_id == content.id)
    )
    scores = await quality.load_scores(db, [version.id])
    return _content_read(
        content,
        version,
        brief,
        count.scalar_one(),
        sources,
        has_image=image.first() is not None,
        score=scores.get(version.id),
    )


async def list_contents(
    db: AsyncSession, brand_id: uuid.UUID, platform: str | None = None, q: str | None = None
) -> list[ContentRead]:
    """Contenus d'une marque (version courante), du plus récent au plus ancien."""
    version_count = (
        select(func.count(ContentVersion.id))
        .where(ContentVersion.content_id == Content.id)
        .correlate(Content)
        .scalar_subquery()
    )
    statement = (
        select(Content, ContentVersion, Brief, version_count)
        .join(Brief, Content.brief_id == Brief.id)
        .join(ContentVersion, Content.current_version_id == ContentVersion.id)
        .where(Brief.brand_id == brand_id)
        .order_by(Content.created_at.desc(), Content.platform, Content.variant_type)
    )
    if platform:
        statement = statement.where(Content.platform == platform)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                ContentVersion.hook.ilike(pattern),
                ContentVersion.body.ilike(pattern),
                ContentVersion.cta.ilike(pattern),
            )
        )
    rows = (await db.execute(statement)).all()
    scores = await quality.load_scores(db, [row[1].id for row in rows])
    sources = await load_fact_sources(db, brand_id)
    illustrated = set(
        (
            await db.execute(
                select(ContentImage.content_id)
                .join(Content, ContentImage.content_id == Content.id)
                .join(Brief, Content.brief_id == Brief.id)
                .where(Brief.brand_id == brand_id)
            )
        ).scalars()
    )
    return [
        _content_read(*row, sources, row[0].id in illustrated, scores.get(row[1].id))
        for row in rows
    ]


async def list_versions(db: AsyncSession, content: Content, brief: Brief) -> list[VersionRead]:
    source = (await load_fact_sources(db, brief.brand_id)).for_brief(brief)
    rows = await db.execute(
        select(ContentVersion)
        .where(ContentVersion.content_id == content.id)
        .order_by(ContentVersion.version_no.desc())
    )
    versions = rows.scalars().all()
    scores = await quality.load_scores(db, [version.id for version in versions])
    return [
        _version_read(version, content.platform, source, scores.get(version.id))
        for version in versions
    ]


# --------------------------------------------------------------------------- #
# Écriture
# --------------------------------------------------------------------------- #
def _variant_fields(variant: GeneratedVariant | VersionRead) -> dict[str, Any]:
    """Champs texte d'une variante, répartis entre colonnes et `extras`."""
    extras = {
        "email_subject": variant.email_subject,
        "email_preview": variant.email_preview,
        "video_script": variant.video_script,
        "pin_title": variant.pin_title,
    }
    return {
        "hook": variant.hook,
        "body": variant.body,
        "cta": variant.cta,
        "hashtags": list(variant.hashtags),
        "keywords": list(variant.keywords),
        "extras": {key: value for key, value in extras.items() if value},
    }


async def _lock_current(db: AsyncSession, content: Content, expected_id: uuid.UUID) -> None:
    """Vérifie la version de départ avant toute écriture sur un contenu existant."""
    current = await db.scalar(
        select(Content.current_version_id).where(Content.id == content.id).with_for_update()
    )
    if current != expected_id:
        raise StaleVersion


async def _add_version(
    db: AsyncSession,
    content: Content,
    fields: dict[str, Any],
    *,
    source: str,
    context: dict[str, Any],
    judgment: quality.Judgment | None = None,
    llm_call_id: uuid.UUID | None = None,
) -> tuple[ContentVersion, QualityScoreRead]:
    """Ajoute une version et en fait la version courante du contenu."""
    last = await db.execute(
        select(func.max(ContentVersion.version_no)).where(ContentVersion.content_id == content.id)
    )
    version = ContentVersion(
        content_id=content.id,
        version_no=(last.scalar_one() or 0) + 1,
        source=source,
        llm_call_id=llm_call_id,
        **fields,
    )
    db.add(version)
    await db.flush()
    content.current_version_id = version.id
    content.title = fields["hook"][:255]
    score = quality.compute_score(
        _version_read(version, content.platform), content.platform, context, judgment
    )
    quality.save_score(db, version.id, score)
    return version, score


async def _generation_context(db: AsyncSession, brief: Brief, brand) -> dict[str, Any]:
    product = (
        await brands_service.get_product(db, brand.id, brief.product_id)
        if brief.product_id
        else None
    )
    audience = (
        await brands_service.get_audience(db, brand.id, brief.audience_id)
        if brief.audience_id
        else None
    )
    return build_context(
        brand=brands_service.brand_profile(brand),
        brand_brief=brands_service.stored_brand_brief(brand),
        audience=brands_service.audience_profile(audience) if audience else None,
        product=brands_service.product_profile(product) if product else None,
        objective=str(brief.objective),
        content_type=brief.content_type,
        language=brief.language,
        instructions=brief.extra_instructions,
        tone=brief.tone,
        topic=brief.topic,
    )


async def analyze_version(
    db: AsyncSession, gateway: AIGateway, version_id: uuid.UUID, user: User
) -> QualityScoreRead:
    """Évalue la version demandée, même si une version plus récente existe."""
    version, content, brief, brand = await get_owned_version(db, version_id, user.id)
    cached = (await quality.load_scores(db, [version_id])).get(version_id)
    if cached and cached.method == "hybrid":
        return cached
    # Une note déjà enregistrée reste consultable même si le quota est épuisé.
    await enforce_ai_quota(user, db)
    context = await _generation_context(db, brief, brand)
    read = _version_read(version, content.platform)
    await db.commit()
    judgments = await run_with_timeout(
        quality.judge(gateway, context, content.platform, [read], user.id)
    )
    score = quality.compute_score(read, content.platform, context, judgments[0])
    saved = await quality.save_analysis(db, version_id, score)
    if saved is None:
        raise NotFoundError
    return saved


async def _generate(
    db: AsyncSession,
    gateway: AIGateway,
    context: dict[str, Any],
    platforms: list[str],
    variant_types: list[str],
    user_id: uuid.UUID,
    analyze: bool,
    previous: dict[str, Any] | None = None,
) -> list[PlatformGeneration]:
    """La génération est prioritaire. L'analyse utilise uniquement le délai restant."""
    await db.commit()  # libère la connexion pendant les appels au modèle
    deadline = asyncio.get_running_loop().time() + get_settings().llm_timeout_seconds
    generations = await run_with_timeout(
        asyncio.gather(
            *(
                generate_for_platform(gateway, context, platform, variant_types, user_id, previous)
                for platform in platforms
            )
        )
    )
    if analyze:
        await _assess_generations(db, gateway, context, generations, user_id, deadline)
    return generations


async def _assess_generations(
    db: AsyncSession,
    gateway: AIGateway,
    context: dict[str, Any],
    generations: list[PlatformGeneration],
    user_id: uuid.UUID,
    deadline: float,
) -> None:
    """Complète les notes locales si le budget et le délai le permettent encore."""
    if asyncio.get_running_loop().time() >= deadline:
        return
    try:
        await check_ai_budget(db, user_id, calls=len(generations))
    except AIQuotaError:
        return
    await db.commit()

    async def assess(batch: PlatformGeneration) -> None:
        try:
            async with asyncio.timeout_at(deadline):
                judgments = await quality.judge(
                    gateway, context, batch.platform, batch.variants, user_id
                )
        except (AIError, TimeoutError) as exc:
            logger.warning("Note locale pour %s (%s)", batch.platform, type(exc).__name__)
            return
        batch.judgments = {
            variant.variant_type: judgment
            for variant, judgment in zip(batch.variants, judgments, strict=True)
        }

    await asyncio.gather(*(assess(batch) for batch in generations))


async def generate_brief(
    db: AsyncSession,
    gateway: AIGateway,
    brief: Brief,
    brand: Brand,
    user_id: uuid.UUID,
    *,
    analyze: bool = False,
) -> list[ContentRead]:
    """Génère les variantes de toutes les plateformes avant de les enregistrer ensemble."""
    context = await _generation_context(db, brief, brand)
    generations = await _generate(
        db, gateway, context, brief.platforms, list(VARIANT_TYPES), user_id, analyze
    )

    created: list[tuple[Content, ContentVersion, QualityScoreRead]] = []
    for generation in generations:
        for variant in generation.variants:
            content = Content(
                brief_id=brief.id,
                platform=generation.platform,
                content_type=brief.content_type,
                variant_type=variant.variant_type,
            )
            db.add(content)
            await db.flush()
            version, score = await _add_version(
                db,
                content,
                _variant_fields(variant),
                source="generated",
                context=context,
                judgment=generation.judgments.get(variant.variant_type),
                llm_call_id=generation.llm_call_id,
            )
            created.append((content, version, score))
    await db.commit()
    sources = await load_fact_sources(db, brief.brand_id)
    return [
        _content_read(content, version, brief, 1, sources, score=score)
        for content, version, score in created
    ]


async def regenerate_content(
    db: AsyncSession,
    gateway: AIGateway,
    content: Content,
    brief: Brief,
    brand: Brand,
    user_id: uuid.UUID,
    *,
    analyze: bool = False,
) -> ContentRead:
    """Nouvelle version, générée, de la même variante."""
    context = await _generation_context(db, brief, brand)
    current = await db.get(ContentVersion, content.current_version_id)
    previous = _variant_fields(_version_read(current, content.platform)) if current else None
    (generation,) = await _generate(
        db, gateway, context, [content.platform], [content.variant_type], user_id, analyze, previous
    )
    await _lock_current(db, content, content.current_version_id)
    await _add_version(
        db,
        content,
        _variant_fields(generation.variants[0]),
        source="generated",
        context=context,
        judgment=generation.judgments.get(content.variant_type),
        llm_call_id=generation.llm_call_id,
    )
    await db.commit()
    return await read_content(db, content, brief)


async def list_recommendations(
    db: AsyncSession, version: ContentVersion
) -> list[RecommendationRead]:
    score = (await quality.load_scores(db, [version.id])).get(version.id)
    return score.recommendations if score else []


async def optimize_version(
    db: AsyncSession,
    gateway: AIGateway,
    version: ContentVersion,
    content: Content,
    brief: Brief,
    brand: Brand,
    user: User,
    categories: list[str] | None,
) -> ContentRead:
    """Révise la version affichée et enregistre ensemble le texte, sa note et les conseils."""
    if content.current_version_id != version.id:
        raise StaleVersion
    score = (await quality.load_scores(db, [version.id])).get(version.id)
    selected = optimization.select_recommendations(score, categories)
    await enforce_ai_quota(user, db)
    context = await _generation_context(db, brief, brand)
    original = _version_read(version, content.platform)
    await db.commit()

    deadline = asyncio.get_running_loop().time() + get_settings().llm_timeout_seconds
    result = await run_with_timeout(
        optimization.rewrite(
            gateway,
            context,
            content.platform,
            content.variant_type or "informative",
            original,
            selected,
            user.id,
        )
    )
    revised = result.output.variants[0]
    batch = PlatformGeneration(content.platform, [revised], result.llm_call_id)
    if score.method == "hybrid":
        await _assess_generations(db, gateway, context, [batch], user.id, deadline)

    # Aucun verrou pendant les appels IA. Une autre édition ou analyse peut avoir abouti.
    await _lock_current(db, content, version.id)
    await db.scalar(
        select(ContentVersion.id).where(ContentVersion.id == version.id).with_for_update()
    )
    latest = (await quality.load_scores(db, [version.id])).get(version.id)
    if latest != score:
        raise StaleVersion
    await quality.mark_applied(
        db, version.id, score.recommendations, {item.category for item in selected}
    )
    await _add_version(
        db,
        content,
        _variant_fields(revised),
        source="optimized",
        context=context,
        judgment=batch.judgments.get(revised.variant_type),
        llm_call_id=result.llm_call_id,
    )
    await db.commit()
    return await read_content(db, content, brief)


async def update_content(
    db: AsyncSession, content: Content, brief: Brief, brand: Brand, payload: ContentUpdate
) -> ContentRead:
    """Édition manuelle : crée une nouvelle version (source « manual »)."""
    current = await db.get(ContentVersion, content.current_version_id)
    optional = {"email_subject", "email_preview", "video_script", "pin_title"}
    changes = {
        name: value
        for name, value in payload.model_dump(exclude_unset=True).items()
        if value is not None or name in optional  # seuls ces champs peuvent être vidés
    }
    merged = _version_read(current, content.platform).model_copy(update=changes)
    context = await _generation_context(db, brief, brand)
    await _lock_current(db, content, current.id)
    await _add_version(db, content, _variant_fields(merged), source="manual", context=context)
    await db.commit()
    return await read_content(db, content, brief)


# --------------------------------------------------------------------------- #
# Mots-clés et hashtags d'une publication (M4)
# --------------------------------------------------------------------------- #
KEYWORDS_TEMPLATE = "keywords_hashtags.v1.j2"
MAX_KEYWORDS = 8


def _balanced(result: KeywordSet, limit: int) -> dict[str, list[str]]:
    """Hashtags sans doublon entre familles, plafonnés au maximum du réseau : la marque
    d'abord, puis la niche et le général à tour de rôle."""
    seen: set[str] = set()
    families: dict[str, list[str]] = {}
    for name in ("hashtags_brand", "hashtags_niche", "hashtags_general"):
        unique = []
        for tag in getattr(result, name):
            if tag.lower() not in seen:
                seen.add(tag.lower())
                unique.append(tag)
        families[name] = unique
    kept: dict[str, list[str]] = {name: [] for name in families}
    kept["hashtags_brand"] = families["hashtags_brand"][: min(3, limit)]
    room = limit - len(kept["hashtags_brand"])
    queues = [("hashtags_niche", list(families["hashtags_niche"])),
              ("hashtags_general", list(families["hashtags_general"]))]  # fmt: skip
    while room > 0 and any(queue for _, queue in queues):
        for name, queue in queues:
            if queue and room > 0:
                kept[name].append(queue.pop(0))
                room -= 1
    return kept


async def suggest_keywords(
    db: AsyncSession, gateway: AIGateway, content: Content, brief: Brief, brand, user_id: uuid.UUID
) -> ContentRead:
    """Demande au modèle les mots-clés et hashtags de la version courante et les garde
    avec cette version. Le texte du post n'est pas modifié."""
    version = await db.get(ContentVersion, content.current_version_id)
    product = (
        await brands_service.get_product(db, brand.id, brief.product_id)
        if brief.product_id
        else None
    )
    rules = get_rules(content.platform)
    context = {
        "brand": brands_service.brand_profile(brand),
        "product": brands_service.product_profile(product) if product else None,
        "rules": rules,
        "language_instruction": LANGUAGE_INSTRUCTIONS[brief.language],
        "post": {
            "accroche": version.hook,
            "texte": version.body,
            "appel_a_l_action": version.cta,
            "scenes": (version.extras or {}).get("video_script"),
        },
    }
    version_id = version.id
    await db.commit()  # libère la connexion pendant l'appel au modèle

    result = await run_with_timeout(
        gateway.run("keywords_hashtags", KEYWORDS_TEMPLATE, context, KeywordSet, user_id)
    )
    limit = rules.hashtags.max
    suggestions = {
        "keywords": result.output.keywords[:MAX_KEYWORDS],
        **_balanced(result.output, limit),
    }
    version = await db.get(ContentVersion, version_id)
    version.extras = {**(version.extras or {}), "suggestions": suggestions}
    await db.commit()
    return await read_content(db, content, brief)
