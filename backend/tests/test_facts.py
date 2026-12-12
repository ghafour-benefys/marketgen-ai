"""Faits inventés : règle dans les prompts et vérification après génération."""

import pytest
from httpx import AsyncClient

from app.ai.facts import build_source, scene_text, unsupported_claims
from app.ai.gateway import render_prompt
from app.ai.rules import get_rules
from app.modules.content.service import build_context
from tests.conftest import API
from tests.fakes import FakeProvider
from tests.test_generation import _batch, _create_brief, _generate, cosmetics  # noqa: F401

BRAND = {
    "name": "Éclat Atlas",
    "sector": "Mode & Beauté",
    "description": "Cosmétiques naturels à l'huile d'argan, fabriqués à Agadir.",
    "tone": "emotionnel",
    "languages": ["fr"],
    "objectives": ["conversion"],
    "words_to_use": ["naturel"],
    "words_to_avoid": ["miracle"],
}
PRODUCT = {
    "name": "Sérum Éclat",
    "description": "Sérum visage léger.",
    "benefits": ["Hydrate", "Illumine"],
    "ingredients": ["huile d'argan"],
    "sales_points": ["Boutique d'Agadir"],
    "price": "249.00",
}
SOURCE = build_source(BRAND, [PRODUCT])


def _found(text: str, source=SOURCE) -> dict[str, list[str]]:
    return {check.category: check.terms for check in unsupported_claims([text], source)}


def test_claims_absent_from_the_product_sheet_are_reported():
    found = _found(
        "Riche en vitamine E et en oméga 6, cliniquement prouvé, certifié bio. "
        "Disponible en pharmacies agréées, livraison gratuite, -30 % ce mois-ci."
    )
    assert found["ingredients"] == ["vitamine", "oméga"]
    assert found["health"] == ["cliniquement", "prouvé"]
    assert found["certification"] == ["bio", "certifié", "agréées"]
    assert found["sales"] == ["pharmacies", "livraison"]
    assert found["offer"] == ["gratuite"]
    assert found["numbers"] == ["6", "30%"]


def test_facts_present_in_the_product_sheet_are_not_reported():
    text = "Notre sérum à l'huile d'argan hydrate et illumine. 249, à la boutique d'Agadir."
    assert _found(text) == {}


def test_a_fact_is_recognised_across_languages():
    """« Argan » et « boutique » saisis en français couvrent leur écriture arabe."""
    assert _found("سيروم بزيت الأركان، فالمحل ديالنا بـ 249") == {}
    darija = "متوفر فالصيدليات، مجرّب سريرياً وفيه الفيتامين، التوصيل فابور، ثمن ٢٠٠"
    found = _found(darija)
    assert found["sales"] == ["فالصيدليات", "التوصيل"]
    assert found["health"] == ["سريرياً", "مجرّب"]
    assert found["ingredients"] == ["الفيتامين"]
    assert found["offer"] == ["فابور"]
    assert found["numbers"] == ["200"]


def test_english_claims_are_reported():
    found = _found("Clinically proven, dermatologist tested. Free shipping, 100% organic.")
    assert set(found) == {"health", "certification", "sales", "offer", "numbers"}
    assert found["numbers"] == ["100%"]


def test_an_invented_currency_is_reported():
    """La fiche dit « 249.00 » sans devise : « 249 USD » (vu chez Groq) est à vérifier."""
    assert _found("At 249 USD, it's a small indulgence.") == {"price": ["usd"]}
    assert _found("Riche en nutriments, à 249 MAD.") == {
        "ingredients": ["nutriments"],
        "price": ["mad"],
    }
    source = build_source(BRAND, [{**PRODUCT, "description": "Sérum visage, 249 DH."}])
    assert _found("Le sérum est à 249 DH, بـ 249 درهم.", source) == {}


def test_list_numbers_and_keycap_emojis_are_not_claims():
    assert _found("1. Nettoyer\n2. Appliquer\n3️⃣ Masser") == {}


def test_scene_numbers_are_not_claims():
    scenes = ["Scène 1 : gros plan sur le flacon", "المشهد 2: لقطة قريبة", "3. Texte à l'écran"]
    assert [scene_text(scene) for scene in scenes] == [
        "gros plan sur le flacon",
        "لقطة قريبة",
        "Texte à l'écran",
    ]
    assert scene_text("30 % de remise à l'écran") == "30 % de remise à l'écran"


def test_extra_instructions_count_as_user_data():
    source = build_source(BRAND, [PRODUCT], "Mettre en avant la livraison gratuite dès 300 DH.")
    assert _found("Livraison gratuite dès 300 dirhams !", source) == {}


def test_similar_words_are_not_confused():
    """« soin » n'est pas « soigne », « biographie » n'est pas « bio », « isolé » n'est pas ISO."""
    assert _found("Un soin fait avec soin. Une biographie isolée, un emballage soigné.") == {}
    assert _found("اكتشفي الروتين ديالك") == {}  # « découvre », pas « guérit »


@pytest.mark.parametrize(
    ("template", "extra"),
    [
        ("generate_post.v1.j2", {"previous": None}),
        ("shorten_post.v1.j2", {"problems": ["trop long"], "variants": []}),
    ],
)
def test_every_content_prompt_forbids_invented_facts(template: str, extra: dict):
    context = build_context(
        brand=BRAND, brand_brief=None, audience=None, product={**PRODUCT, "sales_points": []},
        objective="conversion", content_type="post_social", language="fr", instructions=None,
    )  # fmt: skip
    context |= {"platform": "instagram", "rules": get_rules("instagram"), **extra}
    context["variant_types"] = ["emotional"]
    system, user = (message["content"] for message in render_prompt(template, context))
    assert "N'invente jamais" in system
    assert "pharmacie" in system and "cliniquement prouvé" in system
    if template.startswith("generate"):
        assert "Ingrédients : huile d'argan" in user
        assert "Points de vente : non renseigné" in user


def test_brand_brief_prompt_forbids_invented_facts():
    context = {"brand": BRAND, "audiences": [], "products": [PRODUCT]}
    system, user = (message["content"] for message in render_prompt("brand_brief.v1.j2", context))
    assert "N'invente jamais" in system
    assert "ingrédients : huile d'argan" in user
    assert "points de vente : Boutique d'Agadir" in user


async def test_generated_content_carries_fact_checks(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    body = "Sérum à l'huile d'argan, enrichi en vitamine E. Disponible en pharmacie."
    fake_llm.queue(_batch("instagram", body=body))
    brief = await _create_brief(client, alice, cosmetics, extra_instructions=None)
    contents = await _generate(client, alice, brief)

    checks = {check["category"]: check for check in contents[0]["version"]["fact_checks"]}
    assert checks["ingredients"]["terms"] == ["vitamine"]
    assert checks["ingredients"]["label"] == "Ingrédients ou composition"
    assert checks["sales"]["terms"] == ["pharmacie"]
    assert "numbers" not in checks

    # La bibliothèque et l'historique portent la même vérification.
    library = await client.get(f"{API}/brands/{cosmetics['id']}/contents", headers=alice)
    assert library.json()[0]["version"]["fact_checks"]
    versions = await client.get(f"{API}/contents/{contents[0]['id']}/versions", headers=alice)
    assert versions.json()[0]["fact_checks"]

    # Compléter la fiche produit lève l'avertissement correspondant.
    product_url = f"{API}/brands/{cosmetics['id']}/products/{cosmetics['product']['id']}"
    updated = await client.patch(
        product_url,
        json={"ingredients": ["huile d'argan", "vitamine E"], "sales_points": ["Pharmacies"]},
        headers=alice,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["ingredients"] == ["huile d'argan", "vitamine E"]
    library = await client.get(f"{API}/brands/{cosmetics['id']}/contents", headers=alice)
    assert library.json()[0]["version"]["fact_checks"] == []


async def test_a_manual_edit_is_checked_too(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    fake_llm.queue(_batch("instagram"))
    brief = await _create_brief(client, alice, cosmetics, extra_instructions=None)
    content = (await _generate(client, alice, brief))[0]
    assert content["version"]["fact_checks"] == []

    edited = await client.patch(
        f"{API}/contents/{content['id']}", json={"body": "Guérit l'acné en 7 jours."}, headers=alice
    )
    categories = {check["category"] for check in edited.json()["version"]["fact_checks"]}
    assert categories == {"health", "numbers"}
