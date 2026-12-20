"""M6. Seuils relatifs et recommandations issues de la grille de la version."""

import uuid
from datetime import UTC, datetime

import pytest

from app.modules.content.quality_rules import evaluate_rules
from app.modules.content.recommendations import build_recommendations
from app.modules.content.schemas import QualityCriterionRead, QualityScoreRead, VersionRead


def _criterion(key, points, observation="", ai_comment=None):
    maximum = 20 if key in {"clarity", "audience"} else 15
    return QualityCriterionRead(
        key=key,
        label=key,
        score=points,
        max=maximum,
        rule_fraction=points / maximum,
        rule_comment=observation,
        ai_comment=ai_comment,
    )


def _score(*criteria):
    return QualityScoreRead(
        total=sum(item.score for item in criteria),
        rubric_version="1.0",
        method="hybrid" if any(item.ai_comment for item in criteria) else "rules",
        criteria=list(criteria),
    )


def test_thresholds_are_strict_and_ranked_by_percentage_of_each_maximum():
    score = _score(
        _criterion("brand", 6),
        _criterion("platform", 9),
        _criterion("clarity", 7.99),
        _criterion("audience", 12),
        _criterion("cta", 5.99),
        _criterion("readability", 8.99),
    )
    result = build_recommendations(score, "instagram")
    assert [(item.category, item.severity) for item in result] == [
        ("cta", "high"),
        ("clarity", "high"),
        ("brand", "medium"),
        ("readability", "medium"),
    ]
    assert all(not item.applied for item in result)
    assert not score.recommendations
    assert build_recommendations(_score(_criterion("clarity", 20)), "facebook") == []


def test_action_and_evidence_prefer_the_ai_explanation_without_inventing_details():
    score = _score(
        _criterion("clarity", 0, "Accroche absente.", "Le message mêle deux sujets."),
        _criterion("cta", 0, "Appel à l’action absent."),
        _criterion("readability", 0, "Phrases longues."),
    )
    clarity, cta, readability = build_recommendations(score, "tiktok")
    assert "90 caractères" in clarity.message and "deux sujets" in clarity.message
    assert "Accroche absente" not in clarity.message
    assert "verbe d’action" in cta.message and "Appel à l’action absent." in cta.message
    assert "20 mots" in readability.message and "Phrases longues." in readability.message


def test_missing_brand_or_audience_uses_the_actual_m5_observations():
    version = VersionRead(
        id=uuid.uuid4(),
        version_no=1,
        hook="Une idée pour dimanche",
        body="Découvrez une balade en famille.",
        cta="Découvrez le parcours",
        hashtags=[],
        source="manual",
        created_at=datetime.now(UTC),
    )
    rules = evaluate_rules(version, "facebook", {})
    score = _score(
        _criterion("audience", 10, rules["audience"][1]),
        _criterion("brand", 7.5, rules["brand"][1]),
    )
    audience, brand = build_recommendations(score, "facebook")
    assert "besoin du public" in audience.message and "brief" in audience.message
    assert "profil de marque" in brand.message and "mots" in brand.message
    forbidden = _criterion("brand", 0, "Expression à éviter repérée : « miracle ».")
    suggestion = build_recommendations(_score(forbidden), "instagram")[0]
    assert "Remplacez" in suggestion.message and "miracle" in suggestion.message


@pytest.mark.parametrize(
    ("platform", "issues", "expected"),
    [
        ("x", "longueur", "280 caractères au total"),
        ("email", "objet et aperçu", "objet de 60 caractères"),
        ("pinterest", "titre, mots-clés", "5 à 10 mots-clés"),
        ("instagram", "hashtags, emojis", "15 à 20 hashtags, 2 à 6 emojis"),
        ("facebook", "hashtags", "1 à 3 hashtags"),
        ("linkedin", "longueur", "3000 pour le corps"),
        ("tiktok", "nombre de scènes", "3 à 6 scènes"),
    ],
)
def test_platform_recommendation_uses_the_network_limits(platform, issues, expected):
    score = _score(_criterion("platform", 4, f"Hors format : {issues}."))
    assert expected in build_recommendations(score, platform)[0].message
