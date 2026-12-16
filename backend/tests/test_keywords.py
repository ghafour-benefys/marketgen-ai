"""M4 — mots-clés et hashtags proposés pour une publication."""

import json

from httpx import AsyncClient

from tests.conftest import API
from tests.fakes import FakeProvider
from tests.test_generation import _batch, _create_brief, _generate, cosmetics  # noqa: F401


def _answer(**overrides) -> str:
    payload = {
        "keywords": ["sérum visage", "huile d'argan", "#Hydratation", "sérum visage"],
        "hashtags_general": ["#Beauté", "soin visage", "Skincare"],
        "hashtags_niche": ["ArganMaroc", "beauté", "SérumÉclat"],
        "hashtags_brand": ["Éclat Atlas", "SérumÉclat"],
    }
    payload.update(overrides)
    return json.dumps(payload, ensure_ascii=False)


async def _content(client, headers, brand, fake_llm, platform="instagram") -> dict:
    fake_llm.queue(_batch(platform))
    brief = await _create_brief(client, headers, brand, platforms=[platform])
    return (await _generate(client, headers, brief))[0]


async def test_keywords_and_hashtags_are_classified_cleaned_and_stored(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    content = await _content(client, alice, cosmetics, fake_llm)
    assert content["version"]["suggestions"] is None
    fake_llm.queue(_answer())

    response = await client.post(f"{API}/contents/{content['id']}/keywords", headers=alice)

    assert response.status_code == 200, response.text
    suggestions = response.json()["version"]["suggestions"]
    assert suggestions["keywords"] == ["sérum visage", "huile d'argan", "Hydratation"]
    # Sans #, sans espace, et sans doublon d'une famille à l'autre (la marque passe d'abord).
    assert suggestions["hashtags_brand"] == ["ÉclatAtlas", "SérumÉclat"]
    assert suggestions["hashtags_niche"] == ["ArganMaroc", "beauté"]
    assert suggestions["hashtags_general"] == ["soinvisage", "Skincare"]
    # Le texte du post et son nombre de versions ne changent pas.
    assert response.json()["version_count"] == 1
    assert response.json()["version"]["hashtags"] == content["version"]["hashtags"]

    prompt = fake_llm.calls[-1]["messages"][-1]["content"]
    assert "Accroche emotional" in prompt and "Sérum Éclat" in prompt

    library = await client.get(f"{API}/brands/{cosmetics['id']}/contents", headers=alice)
    stored = {item["id"]: item["version"]["suggestions"] for item in library.json()}
    assert stored[content["id"]] == suggestions


async def test_hashtags_are_capped_to_the_network_limit(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    content = await _content(client, alice, cosmetics, fake_llm, platform="linkedin")
    fake_llm.queue(
        _answer(
            hashtags_general=[f"General{i}" for i in range(10)],
            hashtags_niche=[f"Niche{i}" for i in range(10)],
            hashtags_brand=["EclatAtlas"],
        )
    )

    response = await client.post(f"{API}/contents/{content['id']}/keywords", headers=alice)

    suggestions = response.json()["version"]["suggestions"]
    total = sum(len(suggestions[name]) for name in suggestions if name.startswith("hashtags"))
    assert total == 5  # maximum LinkedIn dans platform_rules.yaml
    assert suggestions["hashtags_brand"] == ["EclatAtlas"]
    assert suggestions["hashtags_niche"] and suggestions["hashtags_general"]


async def test_invented_claims_in_hashtags_are_flagged(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    content = await _content(client, alice, cosmetics, fake_llm)
    fake_llm.queue(_answer(hashtags_niche=["Bio", "Pharmacie"]))

    response = await client.post(f"{API}/contents/{content['id']}/keywords", headers=alice)

    flagged = [
        term.lower()
        for check in response.json()["version"]["suggestions"]["fact_checks"]
        for term in check["terms"]
    ]
    assert any("bio" in term for term in flagged) and any("pharmacie" in term for term in flagged)


async def test_applying_the_hashtags_creates_a_new_version(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    content = await _content(client, alice, cosmetics, fake_llm)
    fake_llm.queue(_answer())
    await client.post(f"{API}/contents/{content['id']}/keywords", headers=alice)

    applied = await client.patch(
        f"{API}/contents/{content['id']}",
        json={"hashtags": ["ÉclatAtlas", "ArganMaroc"]},
        headers=alice,
    )

    assert applied.status_code == 200, applied.text
    assert applied.json()["version_count"] == 2
    assert applied.json()["version"]["hashtags"] == ["ÉclatAtlas", "ArganMaroc"]
    # Les propositions restent attachées à la version analysée, pas à la nouvelle.
    assert applied.json()["version"]["suggestions"] is None


async def test_keywords_refuse_emails_other_users_and_unusable_answers(
    client: AsyncClient, alice: dict, bob: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    content = await _content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}/keywords"
    assert (await client.post(url)).status_code == 401
    assert (await client.post(url, headers=bob)).status_code == 404

    fake_llm.queue('{"keywords": []}', '{"keywords": []}')
    assert (await client.post(url, headers=alice)).status_code == 502

    email = await _content(client, alice, cosmetics, fake_llm, platform="email")
    refused = await client.post(f"{API}/contents/{email['id']}/keywords", headers=alice)
    assert refused.status_code == 422
