"""M1 — analyse du profil de marque."""

import json

from httpx import AsyncClient

from app.ai.providers import FakeProvider
from tests.conftest import API, create_brand, table_rows


async def test_analyze_stores_the_brand_brief(
    client: AsyncClient, alice: dict, brand_payload: dict, fake_llm: FakeProvider, session_factory
):
    brand = await create_brand(client, alice, brand_payload)

    response = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=alice)

    assert response.status_code == 200, response.text
    brief = response.json()
    assert set(brief) == {
        "style_summary",
        "tone_guidelines",
        "vocabulary_to_use",
        "vocabulary_to_avoid",
        "content_strategies",
    }
    assert len(brief["content_strategies"]) == 3
    assert all(strategy["example_topics"] for strategy in brief["content_strategies"])

    # Enregistré dans brands.brand_brief, en JSON.
    stored = (await client.get(f"{API}/brands/{brand['id']}", headers=alice)).json()
    assert json.loads(stored["brand_brief"]) == brief

    # Analyse : température basse, profil de la marque dans le prompt, appel journalisé.
    assert fake_llm.calls[0]["temperature"] == 0.3
    assert "Atlas Café" in fake_llm.calls[0]["messages"][1]["content"]
    calls = await table_rows(session_factory, "llm_calls")
    assert [call["task"] for call in calls] == ["brand_brief"]


async def test_analyze_is_isolated_between_users(
    client: AsyncClient, alice: dict, bob: dict, brand_payload: dict, fake_llm: FakeProvider
):
    brand = await create_brand(client, alice, brand_payload)

    response = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=bob)

    assert response.status_code == 404
    assert fake_llm.calls == []  # aucun appel au modèle pour la marque d'autrui


async def test_unusable_model_output_returns_a_clear_502(
    client: AsyncClient, alice: dict, brand_payload: dict, fake_llm: FakeProvider
):
    brand = await create_brand(client, alice, brand_payload)
    fake_llm.queue("n'importe quoi", "toujours pas du JSON")

    response = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=alice)

    assert response.status_code == 502
    assert "inexploitable" in response.json()["detail"]
    stored = (await client.get(f"{API}/brands/{brand['id']}", headers=alice)).json()
    assert stored["brand_brief"] is None  # rien n'est enregistré
