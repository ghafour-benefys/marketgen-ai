"""M5. Évaluation éditoriale d'une version, indépendante des statistiques de diffusion."""

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gateway import AIGateway
from app.ai.rules import get_rules
from app.core.planned_models import QualityScore, Recommendation
from app.modules.content.models import Content, ContentVersion
from app.modules.content.quality_rules import evaluate_rules
from app.modules.content.recommendations import build_recommendations
from app.modules.content.schemas import (
    GeneratedVariant,
    QualityCriterionRead,
    QualityScoreRead,
    RecommendationRead,
    VersionRead,
)

RUBRIC_VERSION = "1.0"
RUBRIC = {
    "clarity": ("Clarté du message", 20),
    "audience": ("Pertinence pour la cible", 20),
    "brand": ("Cohérence avec la marque", 15),
    "cta": ("Appel à l’action", 15),
    "readability": ("Lisibilité", 15),
    "platform": ("Adaptation à la plateforme", 15),
}


class Grade(BaseModel):
    grade: int = Field(strict=True, ge=0, le=4)
    comment: str = Field(min_length=1, max_length=400)

    @field_validator("comment")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Justification manquante")
        return value.strip()


class Judgment(BaseModel):
    index: int = Field(strict=True, ge=1)
    clarity: Grade
    audience: Grade
    brand: Grade
    cta: Grade
    readability: Grade
    platform: Grade


class Judgments(BaseModel):
    evaluations: list[Judgment] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_indices(self, info: ValidationInfo) -> Self:
        count = (info.context or {}).get("count", len(self.evaluations))
        if sorted(item.index for item in self.evaluations) != list(range(1, count + 1)):
            raise ValueError(f"Une seule évaluation par index, de 1 à {count}, est requise")
        return self


async def judge(
    gateway: AIGateway,
    context: dict[str, Any],
    platform: str,
    variants: Sequence[GeneratedVariant | VersionRead],
    user_id: uuid.UUID,
) -> list[Judgment]:
    """Un seul appel par réseau. Les notes existantes ne sont pas envoyées au juge."""
    fields = {
        "hook",
        "body",
        "cta",
        "hashtags",
        "keywords",
        "email_subject",
        "email_preview",
        "video_script",
        "pin_title",
    }
    posts = [
        {"index": index, **variant.model_dump(include=fields, exclude_none=True)}
        for index, variant in enumerate(variants, start=1)
    ]
    result = await gateway.run(
        "analyze",
        "analyze.v1.j2",
        {
            "brief": {key: value for key, value in context.items() if key != "variant_guides"},
            "rules": get_rules(platform).model_dump(exclude_none=True),
            "posts": posts,
        },
        Judgments,
        user_id,
        validation_context={"count": len(posts)},
    )
    return sorted(result.output.evaluations, key=lambda evaluation: evaluation.index)


def compute_score(
    version: VersionRead, platform: str, context: dict, judgment: Judgment | None = None
) -> QualityScoreRead:
    rules = evaluate_rules(version, platform, context)
    criteria = []
    for key, (label, weight) in RUBRIC.items():
        fraction, comment = rules[key]
        ai: Grade | None = getattr(judgment, key) if judgment else None
        combined = 0.4 * fraction + 0.6 * ai.grade / 4 if ai else fraction
        criteria.append(
            QualityCriterionRead(
                key=key,
                label=label,
                score=round(weight * combined, 2),
                max=weight,
                rule_fraction=fraction,
                rule_comment=comment,
                ai_grade=ai.grade if ai else None,
                ai_comment=ai.comment if ai else None,
            )
        )
    score = QualityScoreRead(
        total=round(sum(criterion.score for criterion in criteria), 2),
        rubric_version=RUBRIC_VERSION,
        method="hybrid" if judgment else "rules",
        criteria=criteria,
    )
    score.recommendations = build_recommendations(score, platform)
    return score


def _read(row: QualityScore) -> QualityScoreRead:
    return QualityScoreRead(
        total=float(row.total), rubric_version=row.rubric_version, **row.criteria
    )


async def load_scores(
    db: AsyncSession, version_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, QualityScoreRead]:
    """Charge les notes et leurs conseils en deux requêtes, même pour toute une marque."""
    if not version_ids:
        return {}
    rows = await db.execute(
        select(QualityScore, Content.platform)
        .join(ContentVersion, ContentVersion.id == QualityScore.version_id)
        .join(Content, Content.id == ContentVersion.content_id)
        .where(
            QualityScore.version_id.in_(version_ids),
            QualityScore.rubric_version == RUBRIC_VERSION,
        )
        .order_by(QualityScore.created_at)
    )
    scores = {}
    platforms = {}
    for row, platform in rows:
        scores[row.version_id] = _read(row)
        platforms[row.version_id] = platform
    if not scores:
        return {}
    saved = await db.scalars(
        select(Recommendation).where(Recommendation.version_id.in_(list(scores)))
    )
    for item in saved:
        scores[item.version_id].recommendations.append(
            RecommendationRead.model_validate(item, from_attributes=True)
        )
    for version_id, score in scores.items():
        if not score.recommendations:
            # Compatibilité avec les scores M5 antérieurs à ce module, sans écrire lors d'un GET.
            score.recommendations = build_recommendations(score, platforms[version_id])
        else:
            order = {
                item.key: (item.score / item.max, index)
                for index, item in enumerate(score.criteria)
            }
            score.recommendations.sort(key=lambda rec: order[rec.category])
    return scores


def _add_recommendations(
    db: AsyncSession, version_id: uuid.UUID, items: list[RecommendationRead]
) -> None:
    db.add_all(Recommendation(version_id=version_id, **item.model_dump()) for item in items)


async def mark_applied(
    db: AsyncSession, version_id: uuid.UUID, items: list[RecommendationRead], selected: set[str]
) -> None:
    """Conserve les conseils d'origine, y compris pour une note antérieure à M6."""
    existing = await db.scalars(
        select(Recommendation).where(Recommendation.version_id == version_id)
    )
    by_category = {row.category: row for row in existing}
    for item in items:
        if item.category in by_category:
            if item.category in selected:
                by_category[item.category].applied = True
        else:
            db.add(
                Recommendation(
                    version_id=version_id,
                    **item.model_dump(exclude={"applied"}),
                    applied=item.category in selected,
                )
            )


def save_score(
    db: AsyncSession,
    version_id: uuid.UUID,
    score: QualityScoreRead,
    row: QualityScore | None = None,
) -> None:
    if row is None:
        row = QualityScore(version_id=version_id, rubric_version=score.rubric_version)
        db.add(row)
    row.total = Decimal(str(score.total))
    row.criteria = score.model_dump(include={"method", "criteria"})
    _add_recommendations(db, version_id, score.recommendations)


async def save_analysis(
    db: AsyncSession, version_id: uuid.UUID, score: QualityScoreRead
) -> QualityScoreRead | None:
    """Sérialise les écritures concurrentes, sans verrou pendant l'appel au modèle."""
    exists = await db.scalar(
        select(ContentVersion.id).where(ContentVersion.id == version_id).with_for_update()
    )
    if exists is None:
        return None
    row = await db.scalar(
        select(QualityScore)
        .where(
            QualityScore.version_id == version_id,
            QualityScore.rubric_version == score.rubric_version,
        )
        .order_by(QualityScore.created_at.desc())
        .limit(1)
    )
    if row and row.criteria["method"] == "hybrid":
        return (await load_scores(db, [version_id]))[version_id]
    # Les conseils dépendent de la version. Ils peuvent subsister même sans note M5.
    previous = await db.execute(
        delete(Recommendation)
        .where(Recommendation.version_id == version_id)
        .returning(Recommendation.category, Recommendation.applied)
    )
    applied = {category for category, used in previous if used}
    for item in score.recommendations:
        item.applied = item.category in applied
    save_score(db, version_id, score, row)
    await db.commit()
    return score
