"""M5 : les indices locaux de qualité ne nécessitent aucun appel à un modèle."""

import uuid
from datetime import UTC, datetime

import pytest

from app.modules.content.quality_rules import evaluate_rules
from app.modules.content.schemas import VersionRead


def _version(**changes) -> VersionRead:
    fields = {
        "id": uuid.uuid4(),
        "version_no": 1,
        "hook": "Un café du matin",
        "body": "Découvrez le café du Maroc en grains ou moulu.",
        "cta": "Commandez votre café",
        "hashtags": ["cafe"],
        "source": "manual",
        "created_at": datetime.now(UTC),
    }
    return VersionRead(**{**fields, **changes})


def test_all_six_checks_match_the_brief_and_score_empty_text_zero():
    context = {
        "brand": {"words_to_use": ["cafe"], "words_to_avoid": ["miracle"]},
        "audience": {"interests": ["Café"], "needs": ["grains"]},
    }
    scores = evaluate_rules(_version(), "facebook", context)
    assert set(scores) == {"clarity", "audience", "brand", "cta", "readability", "platform"}
    assert all(value == 1 and explanation for value, explanation in scores.values())

    empty = evaluate_rules(_version(body="  "), "facebook", context)
    assert all(score == 0 for score, _ in empty.values())


def test_missing_context_is_neutral_and_the_brand_brief_respects_word_boundaries():
    scores = evaluate_rules(_version(), "x", {})
    assert scores["brand"][0] == scores["audience"][0] == 0.5
    context = {"brand_brief": {"vocabulary_to_avoid": ["bio", "solution miracle"]}}
    clean = _version(body="Lire sa biographie.")
    assert evaluate_rules(clean, "x", context)["brand"][0] == 1
    flagged = _version(body="Une solution MIRACLE !")
    assert evaluate_rules(flagged, "x", context)["brand"][0] == 0


@pytest.mark.parametrize("cta", ["Commandez ce café", "Buy now", "جَرِّب القهوة", "شري القهوة"])
def test_cta_recognises_actions_in_each_language(cta):
    assert evaluate_rules(_version(cta=cta), "x", {})["cta"][0] == 1
    assert evaluate_rules(_version(cta=cta.split()[0]), "x", {})["cta"][0] == 0.5
    assert evaluate_rules(_version(cta=""), "x", {})["cta"][0] == 0


def test_arabic_text_and_missing_common_alphabet():
    version = _version(hook="قهوتك", body="القهوة ديالنا زوينة؟ جربها اليوم!", cta="جرب القهوة")
    context = {"audience": {"interests": ["café"]}}
    scores = evaluate_rules(version, "x", context)
    assert scores["audience"][0] == 0.5
    assert scores["readability"][0] == 1
    context = {"audience": {"needs": ["القهوة"]}}
    assert evaluate_rules(version, "x", context)["audience"][0] == 1


def test_readability_and_clarity_penalise_dense_or_repeated_text():
    version = _version(hook="Café " * 22, body="Café " * 65)
    checks = evaluate_rules(version, "x", {})
    assert checks["clarity"][0] < 1
    assert checks["readability"][0] < 0.5
    repeated = _version(hook="Notre café", body="Notre café.")
    assert evaluate_rules(repeated, "x", {})["clarity"][0] < 1


@pytest.mark.parametrize(
    ("platform", "extras"),
    [
        ("email", {"hashtags": [], "email_subject": "Café", "email_preview": "Dégustation"}),
        ("pinterest", {"hashtags": [], "pin_title": "Café", "keywords": list("abcde")}),
        ("tiktok", {"hook": "Café ☕", "hashtags": list("abc"), "video_script": list("abc")}),
        ("instagram", {"hook": "Café ☕🌿", "hashtags": list("abcdefghijklmno")}),
        ("linkedin", {"hashtags": list("abc")}),
    ],
)
def test_specific_platform_fields_are_required(platform, extras):
    assert evaluate_rules(_version(), platform, {})["platform"][0] < 1
    assert evaluate_rules(_version(**extras), platform, {})["platform"][0] == 1


def test_x_counts_the_whole_post_and_joined_emojis():
    assert evaluate_rules(_version(hook="Café 👩🏽‍🍳☕"), "x", {})["platform"][0] == 1
    over = _version(hook="a" * 90, body="b" * 190)
    assert evaluate_rules(over, "x", {})["platform"][0] < 1
