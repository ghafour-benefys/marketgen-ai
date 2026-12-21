"""M6. Conseils par version et réécriture ciblée déclenchée par le propriétaire."""

import asyncio
import json
from uuid import UUID

from sqlalchemy import select

from app.core.planned_models import Recommendation
from tests.conftest import API, table_rows
from tests.test_generation import _batch, _create_brief, _generate, cosmetics  # noqa: F401
from tests.test_quality import _judgments, _studio


async def _local_content(client, headers, brand, fake_llm):
    brief = await _create_brief(client, headers, brand)
    fake_llm.queue(_batch("instagram"))
    return (await _generate(client, headers, brief))[0]


def _rewrite() -> str:
    batch = json.loads(_batch("instagram", cta="Commandez votre sérum"))
    return json.dumps({"variants": batch["variants"][:1]})


async def _stored_flags(session_factory, version_id):
    async with session_factory() as session:
        rows = await session.execute(
            select(Recommendation.category, Recommendation.applied).where(
                Recommendation.version_id == UUID(version_id)
            )
        )
        return dict(rows.all())


async def test_optimize_selected_criterion_preserves_original_and_marks_only_its_advice(
    client, alice, cosmetics, fake_llm, session_factory  # noqa: F811
):
    content = await _local_content(client, alice, cosmetics, fake_llm)
    first = content["version"]
    url = f"{API}/versions/{first['id']}"
    advice = first["quality_score"]["recommendations"]
    by_key = {item["category"]: item for item in advice}
    assert by_key["cta"]["severity"] == "medium" and by_key["audience"]["severity"] == "high"
    assert all(item["message"] and not item["applied"] for item in advice)
    assert (await client.get(f"{url}/recommendations", headers=alice)).json() == advice
    assert len(fake_llm.calls) == 1

    fake_llm.queue(_rewrite())
    response = await client.post(f"{url}/optimize", headers=alice, json={"categories": ["cta"]})
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["id"] == content["id"] and updated["version_count"] == 2
    second = updated["version"]
    assert second["id"] != first["id"] and second["source"] == "optimized"
    assert second["cta"] == "Commandez votre sérum"
    assert second["quality_score"]["method"] == "rules"
    assert "cta" not in {r["category"] for r in second["quality_score"]["recommendations"]}
    assert len(fake_llm.calls) == 2

    history = await client.get(f"{API}/contents/{content['id']}/versions", headers=alice)
    newest, original = history.json()
    assert newest["quality_score"] == second["quality_score"]
    assert original["id"] == first["id"] and original["cta"] == "Commander"
    assert original["quality_score"]["total"] == first["quality_score"]["total"]
    flags = {key: key == "cta" for key in by_key}
    assert await _stored_flags(session_factory, first["id"]) == flags
    previous = (await client.get(f"{url}/recommendations", headers=alice)).json()
    assert previous == original["quality_score"]["recommendations"]
    assert {r["category"]: r["applied"] for r in previous} == flags
    assert (await client.post(f"{url}/optimize", headers=alice)).status_code == 409
    assert len(fake_llm.calls) == 2


async def test_optimize_all_rejudges_hybrid_and_persists_the_new_score(
    client, alice, cosmetics, fake_llm, session_factory  # noqa: F811
):
    fake_llm.queue(_batch("instagram"), _judgments(0, 0, 0), _rewrite(), _judgments(4))
    content = (await _studio(client, alice, cosmetics))[0]
    version = content["version"]
    result = await client.post(f"{API}/versions/{version['id']}/optimize", headers=alice)
    assert result.status_code == 200, result.text
    updated = result.json()["version"]
    score = updated["quality_score"]
    assert score["method"] == "hybrid" and score["recommendations"] == []
    assert all(item["ai_grade"] == 4 for item in score["criteria"])
    assert len(fake_llm.calls) == 4
    advice = version["quality_score"]["recommendations"]
    assert len(advice) == 6
    assert await _stored_flags(session_factory, version["id"]) == {
        item["category"]: True for item in advice
    }
    library = await client.get(f"{API}/brands/{cosmetics['id']}/contents", headers=alice)
    current = next(item for item in library.json() if item["id"] == content["id"])
    assert current["version"]["quality_score"] == score
    assert len(await table_rows(session_factory, "quality_scores")) == 4


async def test_analyzing_again_removes_outdated_advice_and_blocks_empty_optimization(
    client, alice, cosmetics, fake_llm, session_factory  # noqa: F811
):
    content = await _local_content(client, alice, cosmetics, fake_llm)
    version = content["version"]
    url = f"{API}/versions/{version['id']}"
    assert version["quality_score"]["recommendations"]
    fake_llm.queue(_judgments(4))
    score = (await client.post(f"{url}/analyze", headers=alice)).json()
    assert score["recommendations"] == []
    assert (await client.get(f"{url}/recommendations", headers=alice)).json() == []
    assert await _stored_flags(session_factory, version["id"]) == {}
    assert (await client.post(f"{url}/optimize", headers=alice)).status_code == 422
    assert len(fake_llm.calls) == 2


async def test_private_validated_and_quota_limited_before_calling_the_model(
    client, alice, bob, cosmetics, fake_llm, settings  # noqa: F811
):
    content = await _local_content(client, alice, cosmetics, fake_llm)
    url = f"{API}/versions/{content['version']['id']}"
    assert (await client.get(f"{url}/recommendations", headers=bob)).status_code == 404
    assert (await client.post(f"{url}/optimize", headers=bob)).status_code == 404
    for categories in ([], ["cta", "cta"], ["unknown"], ["cta", "clarity"]):
        response = await client.post(
            f"{url}/optimize", headers=alice, json={"categories": categories}
        )
        assert response.status_code == 422
    settings("ai_daily_call_limit", 1)
    assert (await client.post(f"{url}/optimize", headers=alice)).status_code == 429
    assert (await client.get(f"{url}/recommendations", headers=alice)).status_code == 200
    assert len(fake_llm.calls) == 1


async def test_failed_rewrite_preserves_current_version_and_pending_advice(
    client, alice, cosmetics, fake_llm, session_factory  # noqa: F811
):
    content = await _local_content(client, alice, cosmetics, fake_llm)
    version = content["version"]
    fake_llm.queue("{}", "{}")
    result = await client.post(f"{API}/versions/{version['id']}/optimize", headers=alice)
    assert result.status_code == 502 and len(fake_llm.calls) == 3
    history = await client.get(f"{API}/contents/{content['id']}/versions", headers=alice)
    assert history.json() == [version]
    assert len(await table_rows(session_factory, "quality_scores")) == 3
    flags = await _stored_flags(session_factory, version["id"])
    assert flags and not any(flags.values())


async def test_revision_in_progress_never_overwrites_a_new_manual_edit(
    client, alice, cosmetics, fake_llm, monkeypatch, session_factory  # noqa: F811
):
    content = await _local_content(client, alice, cosmetics, fake_llm)
    first_id = content["version"]["id"]
    started = asyncio.Event()
    release = asyncio.Event()
    original_complete = fake_llm.complete

    async def delayed(*args, **kwargs):
        started.set()
        await release.wait()
        return await original_complete(*args, **kwargs)

    monkeypatch.setattr(fake_llm, "complete", delayed)
    fake_llm.queue(_rewrite())
    pending = asyncio.create_task(
        client.post(f"{API}/versions/{first_id}/optimize", headers=alice)
    )
    url = f"{API}/contents/{content['id']}"
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        edit = await client.patch(url, json={"body": "Texte relu par la marque."}, headers=alice)
    finally:
        release.set()
    assert (await pending).status_code == 409
    assert edit.status_code == 200
    history = (await client.get(f"{url}/versions", headers=alice)).json()
    assert len(history) == 2 and history[0] == edit.json()["version"]
    flags = await _stored_flags(session_factory, first_id)
    assert flags and not any(flags.values())


async def test_cta_revision_is_scoped_and_an_unchanged_answer_is_repaired(
    client, alice, cosmetics, fake_llm  # noqa: F811
):
    content = await _local_content(client, alice, cosmetics, fake_llm)
    version = content["version"]
    unchanged = json.loads(_batch("instagram"))["variants"][0]
    unchanged["hook"] = "Autre accroche à ignorer"
    repaired = {**unchanged, "body": "Hors sujet", "cta": "Commandez le sérum"}
    fake_llm.queue(json.dumps({"variants": [unchanged]}), json.dumps({"variants": [repaired]}))
    response = await client.post(
        f"{API}/versions/{version['id']}/optimize", json={"categories": ["cta"]}, headers=alice
    )
    assert response.status_code == 200, response.text
    revised = response.json()["version"]
    assert len(fake_llm.calls) == 3
    assert revised["cta"] == repaired["cta"]
    for field in ("hook", "body", "hashtags", "keywords"):
        assert revised[field] == version[field]
    prompt = fake_llm.calls[1]["messages"][1]["content"]
    assert '"category": "cta"' in prompt and '"category": "brand"' not in prompt


async def test_brand_revision_keeps_omitted_tags_and_manual_keywords(
    client, alice, cosmetics, fake_llm  # noqa: F811
):
    content = await _local_content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}"
    tags = [f"soin{i}" for i in range(15)]
    fields = {"hashtags": tags, "keywords": ["Sérum visage"], "body": "Un miracle !"}
    edited = (await client.patch(url, json=fields, headers=alice)).json()["version"]
    response = json.loads(_batch("instagram", body="Un soin naturel."))["variants"][0]
    del response["hashtags"]
    fake_llm.queue(json.dumps({"variants": [response]}))
    result = await client.post(
        f"{API}/versions/{edited['id']}/optimize", json={"categories": ["brand"]}, headers=alice
    )
    assert result.status_code == 200, result.text
    version = result.json()["version"]
    assert version["body"] == response["body"]
    assert version["hashtags"] == tags and version["keywords"] == fields["keywords"]
