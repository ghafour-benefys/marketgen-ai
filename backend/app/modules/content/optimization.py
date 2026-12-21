"""M6. Réécriture ciblée d'une seule variante à partir des conseils choisis."""

import uuid
from typing import Any, Self

from pydantic import ValidationInfo, model_validator

from app.ai.gateway import AIGateway, GatewayResult
from app.ai.rules import get_rules, length_violations, script_problems
from app.modules.content.schemas import (
    GeneratedBatch,
    GeneratedVariant,
    QualityScoreRead,
    RecommendationRead,
    VersionRead,
)

TEXT_FIELDS = set(GeneratedVariant.model_fields) - {"platform", "variant_type"}


class InvalidSelection(Exception):
    """La demande ne correspond pas aux conseils de la version sélectionnée."""


def select_recommendations(
    score: QualityScoreRead | None, categories: list[str] | None
) -> list[RecommendationRead]:
    if score is None:
        raise InvalidSelection("Évaluez cette version avant de l’optimiser.")
    available = [rec for rec in score.recommendations if not rec.applied]
    if not available:
        raise InvalidSelection("Cette version n’a aucun conseil en attente.")
    if categories is None:
        return available
    selected = [rec for rec in available if rec.category in categories]
    if len(selected) != len(categories):
        raise InvalidSelection("Choisissez les conseils disponibles pour cette version.")
    return selected


class OptimizedBatch(GeneratedBatch):
    """Les contrôles s'exécutent aussi lors de la tentative de correction du modèle."""

    @model_validator(mode="after")
    def _targeted_revision(self, info: ValidationInfo) -> Self:
        context = info.context or {}
        original = context["original"]
        categories = context["categories"]
        variant = self.variants[0]
        if variant.platform != context["platform"]:
            raise ValueError("Conservez la plateforme d’origine.")
        rules = get_rules(variant.platform)
        # Une modification ciblée ne doit pas effacer des champs rédigés manuellement.
        if categories == {"cta"}:
            variant = variant.model_copy(update={**original, "cta": variant.cta})
        elif not categories.intersection({"brand", "platform"}):
            variant.hashtags = original["hashtags"]
            variant.keywords = original["keywords"]
        else:
            if "hashtags" not in variant.model_fields_set:
                variant.hashtags = original["hashtags"]
            else:
                variant.hashtags = variant.hashtags[: rules.hashtags.max]
                if len(variant.hashtags) < rules.hashtags.min <= len(original["hashtags"]):
                    raise ValueError("Conservez le nombre minimal de hashtags du réseau.")
            if rules.keywords:
                variant.keywords = variant.keywords[: rules.keywords.max]
            elif not variant.keywords:
                variant.keywords = original["keywords"]
        for field, platform in (
            ("email_subject", "email"),
            ("email_preview", "email"),
            ("pin_title", "pinterest"),
            ("video_script", "tiktok"),
        ):
            if variant.platform != platform:
                setattr(variant, field, original[field])
        if not all(value.strip() for value in (variant.hook, variant.body, variant.cta)):
            raise ValueError("L’accroche, le corps et l’appel à l’action sont obligatoires.")
        if len(variant.cta) > 255:
            raise ValueError("Limitez l’appel à l’action à 255 caractères.")
        if variant.model_dump(include=TEXT_FIELDS) == original:
            raise ValueError("Le texte est inchangé. Appliquez les conseils sélectionnés.")
        if any(
            issue.length > context["previous_lengths"].get(issue.field, 0)
            for issue in length_violations(variant, rules)
        ):
            raise ValueError("La révision dépasse les limites de longueur de la plateforme.")
        if set(script_problems(variant)) - context["previous_mixed_words"]:
            raise ValueError("La révision introduit des mots mélangeant plusieurs alphabets.")
        self.variants = [variant]
        return self


async def rewrite(
    gateway: AIGateway,
    context: dict[str, Any],
    platform: str,
    variant_type: str,
    version: VersionRead,
    selected: list[RecommendationRead],
    user_id: uuid.UUID,
) -> GatewayResult[OptimizedBatch]:
    rules = get_rules(platform)
    original = version.model_dump(include=TEXT_FIELDS)
    request = {"platform": platform, "variant_types": [variant_type], "original": original}
    return await gateway.run(
        "optimize",
        "optimize.v1.j2",
        {
            **context,
            **request,
            "rules": rules,
            "targets": [item.model_dump(exclude={"applied"}) for item in selected],
        },
        OptimizedBatch,
        user_id,
        validation_context={
            **request,
            "categories": {item.category for item in selected},
            "previous_lengths": {
                item.field: item.length for item in length_violations(version, rules)
            },
            "previous_mixed_words": set(script_problems(version)),
        },
    )
