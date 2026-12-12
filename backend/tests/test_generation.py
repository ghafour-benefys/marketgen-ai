"""M2/M3 — briefs, génération, versions, bibliothèque."""

import json

import pytest
import pytest_asyncio
from httpx import AsyncClient

from app.ai.rules import get_rules, mixed_script_words
from app.core.config import get_settings
from tests.conftest import API, create_brand, table_rows
from tests.fakes import FakeProvider

VARIANTS = ["emotional", "informative", "promotional"]


def _batch(platform: str, **overrides) -> str:
    """Réponse de modèle scriptée pour une plateforme ; `overrides` s'applique à chaque variante."""
    variants = []
    for variant_type in VARIANTS:
        variant = {
            "platform": platform,
            "variant_type": variant_type,
            "hook": f"Accroche {variant_type}",
            "body": f"Corps {variant_type}.",
            "cta": "Commander",
            "hashtags": ["#Argan", "soin visage", "argan"],
        }
        variant.update(overrides)
        variants.append(variant)
    return json.dumps({"variants": variants}, ensure_ascii=False)


@pytest_asyncio.fixture
async def cosmetics(client: AsyncClient, alice: dict) -> dict:
    """Marque de cosmétiques d'Alice, avec un produit et une audience."""
    brand = await create_brand(
        client,
        alice,
        {
            "name": "Éclat Atlas",
            "sector": "Mode & Beauté",
            "description": "Cosmétiques naturels à l'huile d'argan, fabriqués à Agadir.",
            "tone": "emotionnel",
            "languages": ["fr", "darija"],
            "objectives": ["conversion"],
            "brand_guidelines": {"words_to_use": ["naturel"], "words_to_avoid": ["miracle"]},
        },
    )
    base = f"{API}/brands/{brand['id']}"
    product = await client.post(
        f"{base}/products",
        json={"name": "Sérum Éclat", "benefits": ["Hydrate", "Illumine"], "price": "249.00"},
        headers=alice,
    )
    audience = await client.post(
        f"{base}/audiences",
        json={"label": "Femmes actives", "age_min": 25, "age_max": 40, "needs": ["simplicité"]},
        headers=alice,
    )
    return {**brand, "product": product.json(), "audience": audience.json()}


async def _create_brief(client: AsyncClient, headers: dict, brand: dict, **overrides) -> dict:
    payload = {
        "product_id": brand["product"]["id"],
        "audience_id": brand["audience"]["id"],
        "objective": "conversion",
        "platforms": ["instagram"],
        "language": "fr",
        "content_type": "post_social",
        "extra_instructions": "Mettre en avant la livraison gratuite.",
    }
    payload.update(overrides)
    response = await client.post(
        f"{API}/brands/{brand['id']}/briefs", json=payload, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _generate(client: AsyncClient, headers: dict, brief: dict) -> list[dict]:
    response = await client.post(f"{API}/briefs/{brief['id']}/generate", headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# Briefs
# --------------------------------------------------------------------------- #
async def test_create_brief(client: AsyncClient, alice: dict, cosmetics: dict):
    brief = await _create_brief(client, alice, cosmetics, platforms=["instagram", "instagram"])

    assert brief["brand_id"] == cosmetics["id"]
    assert brief["objective"] == "conversion"
    assert brief["platforms"] == ["instagram"]  # dédoublonné
    assert brief["extra_instructions"] == "Mettre en avant la livraison gratuite."


async def test_brief_validation(client: AsyncClient, alice: dict, cosmetics: dict):
    url = f"{API}/brands/{cosmetics['id']}/briefs"
    valid = {"objective": "conversion", "platforms": ["instagram"], "language": "fr"}
    for field, value in [
        ("platforms", []),
        ("platforms", ["snapchat"]),
        ("language", "es"),
        ("objective", "viralite"),
        ("content_type", "poeme"),
    ]:
        response = await client.post(url, json={**valid, field: value}, headers=alice)
        assert response.status_code == 422, f"{field}={value!r}"


async def test_brief_rejects_a_product_from_another_brand(
    client: AsyncClient, alice: dict, cosmetics: dict, brand_payload: dict
):
    other = await create_brand(client, alice, brand_payload)
    response = await client.post(
        f"{API}/brands/{other['id']}/briefs",
        json={
            "product_id": cosmetics["product"]["id"],
            "objective": "conversion",
            "platforms": ["instagram"],
            "language": "fr",
        },
        headers=alice,
    )
    assert response.status_code == 404


# --------------------------------------------------------------------------- #
# Génération
# --------------------------------------------------------------------------- #
async def test_generate_creates_three_variants_per_platform(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider, session_factory
):
    await client.post(f"{API}/brands/{cosmetics['id']}/analyze", headers=alice)
    brief = await _create_brief(
        client, alice, cosmetics, platforms=["instagram", "email", "tiktok"]
    )

    contents = await _generate(client, alice, brief)

    assert len(contents) == 9
    assert {(c["platform"], c["variant_type"]) for c in contents} == {
        (platform, variant) for platform in ["instagram", "email", "tiktok"] for variant in VARIANTS
    }
    for content in contents:
        version = content["version"]
        assert content["brand_id"] == cosmetics["id"]
        assert content["language"] == "fr"
        assert content["version_count"] == 1
        assert version["version_no"] == 1 and version["source"] == "generated"
        assert version["hook"] and version["body"] and version["cta"]
        assert content["title"] == version["hook"]
        assert version["warnings"] == []
        rules = get_rules(content["platform"])
        assert rules.hashtags.min <= len(version["hashtags"]) <= rules.hashtags.max
        if content["platform"] == "email":
            assert version["email_subject"] and len(version["email_subject"]) <= 60
            assert version["email_preview"]
        if content["platform"] == "tiktok":
            assert len(version["video_script"]) >= 3

    # Un appel au modèle par plateforme (+ l'analyse), température de création.
    generation_calls = fake_llm.calls[1:]
    assert len(generation_calls) == 3
    assert {call["temperature"] for call in generation_calls} == {0.8}

    # Le contexte complet part au modèle : Brand Brief, audience, produit, objectif,
    # règles de la plateforme, langue et consignes.
    instagram_call = next(
        call
        for call in generation_calls
        if "<plateforme>instagram" in call["messages"][0]["content"]
    )
    system, user = (message["content"] for message in instagram_call["messages"])
    assert "125 caractères maximum" in system and "augmenter les conversions" in system
    for expected in [
        "Pédagogie de la routine",  # Brand Brief
        "Femmes actives",  # audience
        "Sérum Éclat",  # produit
        "livraison gratuite",  # consignes
    ]:
        assert expected in user

    # En base : chaque version est liée à l'appel LLM qui l'a produite.
    versions = await table_rows(session_factory, "content_versions")
    calls = await table_rows(session_factory, "llm_calls")
    assert len(versions) == 9
    assert [call["task"] for call in calls].count("generate_post") == 3
    assert {version["llm_call_id"] for version in versions} <= {call["id"] for call in calls}
    assert all(version["llm_call_id"] for version in versions)


async def test_hashtags_are_cleaned_and_capped(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    fake_llm.queue(_batch("facebook", hashtags=["#Argan", "soin visage", "argan", "#bio", "Argan"]))
    brief = await _create_brief(client, alice, cosmetics, platforms=["facebook"])

    contents = await _generate(client, alice, brief)

    # Sans « # » ni espace, sans doublon, et au plus 3 sur Facebook.
    assert contents[0]["version"]["hashtags"] == ["Argan", "soinvisage", "argan"]


async def test_too_long_text_triggers_exactly_one_shortening_call(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider, session_factory
):
    limit = get_rules("instagram").hook_max_chars
    fake_llm.queue(_batch("instagram", hook="x" * (limit + 40)), _batch("instagram"))
    brief = await _create_brief(client, alice, cosmetics)

    contents = await _generate(client, alice, brief)

    assert len(fake_llm.calls) == 2
    shorten_system, shorten_user = (m["content"] for m in fake_llm.calls[1]["messages"])
    assert "<tache>shorten_post</tache>" in shorten_system
    assert f"l'accroche fait {limit + 40} caractères (maximum {limit})" in shorten_user
    for content in contents:
        assert len(content["version"]["hook"]) <= limit
        assert content["version"]["warnings"] == []
    tasks = [call["task"] for call in await table_rows(session_factory, "llm_calls")]
    assert tasks == ["generate_post", "shorten_post"]


async def test_text_still_too_long_after_shortening_is_kept_with_a_warning(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    limit = get_rules("email").email_subject_max_chars
    long_email = _batch(
        "email", email_subject="s" * (limit + 5), email_preview="Aperçu", hashtags=[]
    )
    fake_llm.queue(long_email, long_email)
    brief = await _create_brief(client, alice, cosmetics, platforms=["email"])

    contents = await _generate(client, alice, brief)

    assert len(fake_llm.calls) == 2  # une seule demande de raccourcissement
    assert contents[0]["version"]["warnings"] == [
        f"Trop long : l'objet fait {limit + 5} caractères (maximum {limit})"
    ]


async def test_wrong_variants_are_repaired(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    only_two = json.loads(_batch("instagram"))
    only_two["variants"].pop()
    fake_llm.queue(json.dumps(only_two), _batch("instagram"))
    brief = await _create_brief(client, alice, cosmetics)

    contents = await _generate(client, alice, brief)

    assert [content["variant_type"] for content in contents] == VARIANTS
    assert "variantes attendues" in fake_llm.calls[1]["messages"][-1]["content"]


async def test_failed_generation_saves_nothing(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    fake_llm.queue("pas du JSON", "toujours pas")
    brief = await _create_brief(client, alice, cosmetics)

    response = await client.post(f"{API}/briefs/{brief['id']}/generate", headers=alice)

    assert response.status_code == 502
    library = await client.get(f"{API}/brands/{cosmetics['id']}/contents", headers=alice)
    assert library.json() == []


async def test_generation_times_out(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider, monkeypatch
):
    monkeypatch.setattr(get_settings(), "llm_timeout_seconds", 0.05)
    fake_llm.delay = 0.5
    brief = await _create_brief(client, alice, cosmetics)

    response = await client.post(f"{API}/briefs/{brief['id']}/generate", headers=alice)

    assert response.status_code == 504
    assert "n'a pas répondu" in response.json()["detail"]


async def test_arabic_and_darija_content_is_generated_in_the_requested_language(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    brief = await _create_brief(client, alice, cosmetics, language="darija")

    contents = await _generate(client, alice, brief)

    assert contents[0]["language"] == "darija"
    assert "darija marocaine" in fake_llm.calls[0]["messages"][0]["content"]


# --------------------------------------------------------------------------- #
# Versions : régénération et édition manuelle
# --------------------------------------------------------------------------- #
async def test_regenerate_adds_a_generated_version_of_the_same_variant(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    brief = await _create_brief(client, alice, cosmetics)
    content = (await _generate(client, alice, brief))[1]  # variante informative
    fake_llm.queue(
        json.dumps(
            {
                "variants": [
                    {
                        "platform": "instagram",
                        "variant_type": "informative",
                        "hook": "Nouvelle accroche",
                        "body": "Nouveau corps.",
                        "cta": "Essayer",
                        "hashtags": ["argan"],
                    }
                ]
            }
        )
    )

    response = await client.post(f"{API}/contents/{content['id']}/regenerate", headers=alice)

    assert response.status_code == 200, response.text
    regenerated = response.json()
    assert regenerated["id"] == content["id"]
    assert regenerated["variant_type"] == "informative"
    assert regenerated["version_count"] == 2
    assert regenerated["version"]["version_no"] == 2
    assert regenerated["version"]["source"] == "generated"
    assert regenerated["version"]["hook"] == regenerated["title"] == "Nouvelle accroche"

    # Le modèle reçoit la seule variante demandée, et la version à ne pas répéter.
    system, user = (message["content"] for message in fake_llm.calls[-1]["messages"])
    assert "<variantes>informative</variantes>" in system
    assert content["version"]["body"] in user


async def test_manual_edit_creates_a_manual_version_and_keeps_history(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    brief = await _create_brief(client, alice, cosmetics)
    content = (await _generate(client, alice, brief))[0]
    calls_before = len(fake_llm.calls)

    response = await client.patch(
        f"{API}/contents/{content['id']}",
        json={"body": "Corps réécrit à la main.", "hashtags": ["#Fait Main"]},
        headers=alice,
    )

    assert response.status_code == 200, response.text
    edited = response.json()["version"]
    assert edited["version_no"] == 2 and edited["source"] == "manual"
    assert edited["body"] == "Corps réécrit à la main."
    assert edited["hashtags"] == ["FaitMain"]
    assert edited["hook"] == content["version"]["hook"]  # champs non envoyés conservés
    assert len(fake_llm.calls) == calls_before  # aucune IA pour une édition manuelle

    versions = await client.get(f"{API}/contents/{content['id']}/versions", headers=alice)
    assert [(v["version_no"], v["source"]) for v in versions.json()] == [
        (2, "manual"),
        (1, "generated"),
    ]
    assert versions.json()[1]["body"] == content["version"]["body"]

    empty = await client.patch(f"{API}/contents/{content['id']}", json={}, headers=alice)
    assert empty.status_code == 422


# --------------------------------------------------------------------------- #
# Bibliothèque
# --------------------------------------------------------------------------- #
async def test_library_filters_by_platform_and_text(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    brief = await _create_brief(client, alice, cosmetics, platforms=["instagram", "linkedin"])
    contents = await _generate(client, alice, brief)
    target = next(c for c in contents if c["platform"] == "linkedin")
    await client.patch(
        f"{API}/contents/{target['id']}", json={"body": "Mot rare : pistache."}, headers=alice
    )
    url = f"{API}/brands/{cosmetics['id']}/contents"

    everything = (await client.get(url, headers=alice)).json()
    linkedin = (await client.get(url, params={"platform": "linkedin"}, headers=alice)).json()
    search = (await client.get(url, params={"q": "PISTACHE"}, headers=alice)).json()
    both = await client.get(url, params={"platform": "instagram", "q": "pistache"}, headers=alice)
    invalid = await client.get(url, params={"platform": "snapchat"}, headers=alice)

    assert len(everything) == 6
    assert len(linkedin) == 3 and {c["platform"] for c in linkedin} == {"linkedin"}
    assert [c["id"] for c in search] == [target["id"]]  # recherche sur la version courante
    assert search[0]["version_count"] == 2
    assert both.json() == []
    assert invalid.status_code == 422


# --------------------------------------------------------------------------- #
# Isolation
# --------------------------------------------------------------------------- #
async def test_contents_are_isolated_between_brands(
    client: AsyncClient, alice: dict, cosmetics: dict, brand_payload: dict
):
    other = await create_brand(client, alice, brand_payload)
    brief = await _create_brief(client, alice, cosmetics)
    await _generate(client, alice, brief)

    mine = await client.get(f"{API}/brands/{cosmetics['id']}/contents", headers=alice)
    others = await client.get(f"{API}/brands/{other['id']}/contents", headers=alice)
    stats = (await client.get(f"{API}/brands/stats", headers=alice)).json()

    assert len(mine.json()) == 3
    assert others.json() == []
    assert stats["contents"] == 3


async def test_another_user_cannot_reach_briefs_or_contents(
    client: AsyncClient, alice: dict, bob: dict, cosmetics: dict, fake_llm: FakeProvider
):
    brief = await _create_brief(client, alice, cosmetics)
    content = (await _generate(client, alice, brief))[0]
    calls_before = len(fake_llm.calls)

    attempts = [
        ("POST", f"{API}/brands/{cosmetics['id']}/analyze", None),
        (
            "POST",
            f"{API}/brands/{cosmetics['id']}/briefs",
            {"objective": "conversion", "platforms": ["instagram"], "language": "fr"},
        ),
        ("POST", f"{API}/briefs/{brief['id']}/generate", None),
        ("GET", f"{API}/brands/{cosmetics['id']}/contents", None),
        ("GET", f"{API}/contents/{content['id']}/versions", None),
        ("POST", f"{API}/contents/{content['id']}/regenerate", None),
        ("PATCH", f"{API}/contents/{content['id']}", {"body": "Piraté"}),
    ]
    for method, url, body in attempts:
        response = await client.request(method, url, json=body, headers=bob)
        assert response.status_code == 404, f"{method} {url}"

    assert len(fake_llm.calls) == calls_before  # aucun appel au modèle déclenché par Bob
    assert (await client.get(f"{API}/brands/stats", headers=bob)).json()["contents"] == 0
    untouched = await client.get(f"{API}/contents/{content['id']}/versions", headers=alice)
    assert [version["version_no"] for version in untouched.json()] == [1]


@pytest.mark.parametrize("path", ["briefs/{id}/generate", "contents/{id}/regenerate"])
async def test_generation_endpoints_require_authentication(client: AsyncClient, path: str):
    response = await client.post(f"{API}/{path.format(id='00000000-0000-0000-0000-000000000000')}")
    assert response.status_code == 401


# --------------------------------------------------------------------------- #
# Pinterest, X, ton et compteur de caractères
# --------------------------------------------------------------------------- #
async def test_pinterest_has_a_pin_title_an_seo_description_and_keywords(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    brief = await _create_brief(client, alice, cosmetics, platforms=["pinterest"])
    contents = await _generate(client, alice, brief)

    rules = get_rules("pinterest")
    assert len(contents) == 3
    for content in contents:
        version = content["version"]
        assert 0 < len(version["pin_title"]) <= rules.pin_title_max_chars
        assert rules.keywords.min <= len(version["keywords"]) <= rules.keywords.max
        assert version["hashtags"] == []
        assert version["char_scope"] == "body"
        assert version["char_count"] == len(version["body"])
        assert version["char_limit"] == rules.body_max_chars
    system = fake_llm.calls[0]["messages"][0]["content"]
    assert "pin_title" in system and "keywords" in system


async def test_pinterest_without_a_pin_title_is_repaired(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    fake_llm.queue(_batch("pinterest"))  # ni pin_title ni keywords : réponse refusée
    brief = await _create_brief(client, alice, cosmetics, platforms=["pinterest"])

    contents = await _generate(client, alice, brief)

    assert len(fake_llm.calls) == 2
    assert "pin_title" in fake_llm.calls[1]["messages"][-1]["content"]
    assert all(content["version"]["pin_title"] for content in contents)


async def test_keywords_keep_their_spaces_and_can_be_edited(
    client: AsyncClient, alice: dict, cosmetics: dict
):
    brief = await _create_brief(client, alice, cosmetics, platforms=["pinterest"])
    content = (await _generate(client, alice, brief))[0]

    response = await client.patch(
        f"{API}/contents/{content['id']}",
        json={"pin_title": "Routine argan", "keywords": ["#soin visage", "Soin Visage", " argan "]},
        headers=alice,
    )

    assert response.status_code == 200, response.text
    version = response.json()["version"]
    assert version["pin_title"] == "Routine argan"
    assert version["keywords"] == ["soin visage", "argan"]


async def test_x_counts_the_whole_post_against_280_characters(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    brief = await _create_brief(client, alice, cosmetics, platforms=["x"])
    contents = await _generate(client, alice, brief)

    assert len(fake_llm.calls) == 1  # rien à raccourcir
    for content in contents:
        version = content["version"]
        assert version["char_scope"] == "post"
        assert version["char_limit"] == 280
        assert 0 < version["char_count"] <= 280
        assert 1 <= len(version["hashtags"]) <= 2
        assert version["warnings"] == []


async def test_x_post_over_280_characters_is_shortened(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    # Chaque champ respecte sa limite, mais l'ensemble dépasse 280 caractères.
    fake_llm.queue(_batch("x", hook="h" * 95, body="b" * 195, hashtags=["argan"]))
    brief = await _create_brief(client, alice, cosmetics, platforms=["x"])

    contents = await _generate(client, alice, brief)

    assert len(fake_llm.calls) == 2
    assert "la publication entière" in fake_llm.calls[1]["messages"][1]["content"]
    assert all(content["version"]["char_count"] <= 280 for content in contents)


async def test_brief_tone_is_validated_and_sent_to_the_model(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    url = f"{API}/brands/{cosmetics['id']}/briefs"
    valid = {"objective": "conversion", "platforms": ["instagram"], "language": "fr"}
    refused = await client.post(url, json={**valid, "tone": "agressif"}, headers=alice)
    assert refused.status_code == 422

    brief = await _create_brief(client, alice, cosmetics, tone="fun")
    assert brief["tone"] == "fun"
    await _generate(client, alice, brief)
    assert "Ton demandé pour cette génération : fun" in fake_llm.calls[-1]["messages"][0]["content"]

    without = await _create_brief(client, alice, cosmetics)
    assert without["tone"] is None
    await _generate(client, alice, without)
    assert "Ton demandé pour cette génération" not in fake_llm.calls[-1]["messages"][0]["content"]


async def test_instagram_gets_fifteen_to_twenty_hashtags(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    fake_llm.queue(_batch("instagram", hashtags=[f"tag{index}" for index in range(30)]))
    brief = await _create_brief(client, alice, cosmetics)

    contents = await _generate(client, alice, brief)

    assert all(len(content["version"]["hashtags"]) == 20 for content in contents)  # plafonné
    assert "entre 15 et 20" in fake_llm.calls[0]["messages"][0]["content"]


# --------------------------------------------------------------------------- #
# Mots mélangeant deux alphabets (darija, arabe…)
# --------------------------------------------------------------------------- #
def test_mixed_script_words_are_detected():
    assert mixed_script_words("شحال زوين نهار تبداه بريتuel هادئ") == ["بريتuel"]
    assert mixed_script_words("خلاصة د Jоd دالخدمة") == ["Jоd"]  # « о » cyrillique
    # Un nom latin isolé, des chiffres, des emojis ou de la ponctuation ne posent pas problème.
    assert mixed_script_words("السيروم ديال Éclat Atlas بـ 249 درهم ✨ (100% طبيعي)") == []
    assert mixed_script_words("Un rituel naturel à l'huile d'argan.") == []
    assert mixed_script_words(None) == []


async def test_variants_with_mixed_script_words_are_regenerated(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    fake_llm.queue(_batch("instagram", body="نهار تبداه بريتuel هادئ"))
    brief = await _create_brief(client, alice, cosmetics, language="darija")

    contents = await _generate(client, alice, brief)

    assert len(fake_llm.calls) == 2  # une génération, puis UNE régénération
    system, user = (message["content"] for message in fake_llm.calls[1]["messages"])
    assert "بريتuel" in user and "mélangeant deux alphabets" in user
    for content in contents:
        assert mixed_script_words(content["version"]["body"]) == []
        assert content["version"]["warnings"] == []


async def test_only_the_faulty_variant_is_regenerated(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    batch = json.loads(_batch("instagram"))
    batch["variants"][1]["hook"] = "عناية بريتuel"
    fake_llm.queue(json.dumps(batch, ensure_ascii=False))
    brief = await _create_brief(client, alice, cosmetics, language="darija")

    contents = await _generate(client, alice, brief)

    assert "<variantes>informative</variantes>" in fake_llm.calls[1]["messages"][0]["content"]
    assert [content["variant_type"] for content in contents] == list(VARIANTS)
    assert contents[0]["version"]["hook"] == "Accroche emotional"  # variante saine conservée
    assert mixed_script_words(contents[1]["version"]["hook"]) == []


async def test_mixed_words_left_after_regeneration_are_reported(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    faulty = _batch("instagram", body="نهار تبداه بريتuel هادئ")
    fake_llm.queue(faulty, faulty)
    brief = await _create_brief(client, alice, cosmetics, language="darija")

    contents = await _generate(client, alice, brief)

    assert len(fake_llm.calls) == 2  # jamais plus d'une régénération
    assert contents[0]["version"]["warnings"] == ["Mots mélangeant deux alphabets : بريتuel"]


async def test_post_topic_is_stored_and_sent_to_the_model(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider
):
    brief = await _create_brief(client, alice, cosmetics, topic="  Lancement du sérum, -20 %  ")
    assert brief["topic"] == "Lancement du sérum, -20 %"
    fake_llm.queue(_batch("instagram", body="Le sérum arrive : -20 % pour son lancement."))
    contents = await _generate(client, alice, brief)
    user_message = fake_llm.calls[-1]["messages"][1]["content"]
    assert "Sujet du post : Lancement du sérum, -20 %" in user_message
    # Le sujet est une donnée saisie : son chiffre n'est pas signalé comme inventé.
    assert contents[0]["version"]["fact_checks"] == []

    without = await _create_brief(client, alice, cosmetics)
    assert without["topic"] is None
    await _generate(client, alice, without)
    assert "Sujet du post : libre" in fake_llm.calls[-1]["messages"][1]["content"]

    too_long = await client.post(
        f"{API}/brands/{cosmetics['id']}/briefs",
        json={"objective": "conversion", "platforms": ["x"], "language": "fr", "topic": "a" * 301},
        headers=alice,
    )
    assert too_long.status_code == 422
