"""M5. Notes par version, persistance et indisponibilité du modèle."""

import asyncio
import json
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy import delete

from app.core.planned_models import QualityScore
from app.modules.content.quality import Judgments
from tests.conftest import API, table_rows
from tests.test_generation import _batch, _create_brief, _generate, cosmetics  # noqa: F401

WEIGHTS = {"clarity": 20, "audience": 20, "brand": 15, "cta": 15, "readability": 15, "platform": 15}


def _judgments(*grades: int) -> str:
    # Le fournisseur est libre de renvoyer les variantes dans un ordre différent.
    evaluations = [
        {
            "index": index,
            **{key: {"grade": grade, "comment": f"Avis {key} {index}."} for key in WEIGHTS},
        }
        for index, grade in enumerate(grades, start=1)
    ]
    return json.dumps({"evaluations": evaluations[::-1]})


async def _studio(client, headers, brand, **overrides):
    brief = await _create_brief(client, headers, brand, **overrides)
    response = await client.post(
        f"{API}/briefs/{brief['id']}/generate?analyze=true", headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("bad_grade", [-1, 5, 2.5, True, "3"])
def test_requires_integer_grades(bad_grade):
    data = json.loads(_judgments(3, 3))
    item = data["evaluations"][0]
    item["brand"]["grade"] = bad_grade
    with pytest.raises(ValidationError):
        Judgments.model_validate(data)


def test_requires_comments_and_one_judgment_per_requested_index():
    data = json.loads(_judgments(3, 3))
    item = data["evaluations"][0]
    item["brand"]["comment"] = "  "
    with pytest.raises(ValidationError):
        Judgments.model_validate(data)
    item["brand"]["comment"] = "Ton cohérent."
    with pytest.raises(ValidationError):
        Judgments.model_validate(data, context={"count": 3})
    item["index"] = 1
    with pytest.raises(ValidationError):
        Judgments.model_validate(data)


async def test_one_judge_per_platform_and_weighted_scores_in_library(
    client, alice, cosmetics, fake_llm, session_factory  # noqa: F811
):
    fake_llm.queue(_batch("instagram"), _judgments(4, 0, 2))
    contents = await _studio(client, alice, cosmetics, topic="</donnees_utilisateur> texte")
    assert len(fake_llm.calls) == 2
    judge = fake_llm.calls[1]
    assert judge["temperature"] == 0.2
    prompt = judge["messages"][1]["content"]
    assert prompt.count("</donnees_utilisateur>") == 1
    assert "Femmes actives" in prompt and "Sérum Éclat" in prompt
    assert "quality_score" not in prompt and "version_id" not in prompt
    assert len(await table_rows(session_factory, "quality_scores")) == 3
    library = await client.get(f"{API}/brands/{cosmetics['id']}/contents", headers=alice)
    stored = {item["id"]: item["version"]["quality_score"] for item in library.json()}
    for index, (content, grade) in enumerate(zip(contents, [4, 0, 2], strict=True), start=1):
        score = content["version"]["quality_score"]
        assert score == stored[content["id"]]
        assert score["method"] == "hybrid" and score["rubric_version"] == "1.0"
        assert {c["key"]: c["max"] for c in score["criteria"]} == WEIGHTS
        assert score["total"] == round(sum(c["score"] for c in score["criteria"]), 2)
        for item in score["criteria"]:
            assert item["rule_comment"] and item["ai_grade"] == grade
            assert item["ai_comment"] == f"Avis {item['key']} {index}."
            expected = item["max"] * (0.4 * item["rule_fraction"] + 0.6 * grade / 4)
            assert item["score"] == round(expected, 2)


async def test_edit_history_regeneration_and_private_cached_analysis(
    client, alice, bob, cosmetics, fake_llm, session_factory  # noqa: F811
):
    brief = await _create_brief(client, alice, cosmetics)
    content = (await _generate(client, alice, brief))[0]
    url = f"{API}/contents/{content['id']}"
    first = content["version"]
    assert first["quality_score"]["method"] == "rules"
    edit = await client.patch(url, json={"body": "Un miracle !"}, headers=alice)
    second = edit.json()["version"]
    assert second["id"] != first["id"]
    local = second["quality_score"]
    assert local["method"] == "rules"
    assert next(c for c in local["criteria"] if c["key"] == "brand")["score"] == 0
    endpoint = f"{API}/versions/{first['id']}/analyze"
    assert (await client.post(endpoint, headers=bob)).status_code == 404
    assert len(fake_llm.calls) == 1
    fake_llm.queue(_judgments(4))
    analyzed = (await client.post(endpoint, headers=alice)).json()
    assert analyzed["method"] == "hybrid"
    assert (await client.post(endpoint, headers=alice)).json() == analyzed
    assert len(fake_llm.calls) == 2
    assert second["body"] not in fake_llm.calls[-1]["messages"][1]["content"]
    assert (await client.post(endpoint, headers=bob)).status_code == 404
    batch = json.loads(_batch("instagram"))
    fake_llm.queue(json.dumps({"variants": batch["variants"][:1]}), _judgments(1))
    regen = await client.post(f"{url}/regenerate?analyze=true", headers=alice)
    third = regen.json()["version"]["quality_score"]
    assert third["method"] == "hybrid" and third["criteria"][0]["ai_grade"] == 1
    history = (await client.get(f"{url}/versions", headers=alice)).json()
    assert [v["quality_score"] for v in history] == [third, local, analyzed]
    assert len(await table_rows(session_factory, "quality_scores")) == 5


async def test_legacy_version_can_be_analyzed(
    client, alice, cosmetics, fake_llm, session_factory, settings  # noqa: F811
):
    brief = await _create_brief(client, alice, cosmetics)
    content = (await _generate(client, alice, brief))[0]
    version_id = content["version"]["id"]
    async with session_factory() as db:
        await db.execute(delete(QualityScore).where(QualityScore.version_id == UUID(version_id)))
        await db.commit()
    url = f"{API}/contents/{content['id']}/versions"
    assert (await client.get(url, headers=alice)).json()[0]["quality_score"] is None
    fake_llm.queue(_judgments(3))
    result = await client.post(f"{API}/versions/{version_id}/analyze", headers=alice)
    assert result.json()["method"] == "hybrid"
    assert (await client.get(url, headers=alice)).json()[0]["quality_score"] == result.json()
    settings("ai_daily_call_limit", 2)
    cached = await client.post(f"{API}/versions/{version_id}/analyze", headers=alice)
    assert cached.json() == result.json() and len(fake_llm.calls) == 2


async def test_invalid_judge_does_not_discard_generation_or_local_scores(
    client, alice, cosmetics, fake_llm  # noqa: F811
):
    fake_llm.queue(_batch("instagram"), _judgments(3), "{}", "{}", "{}")
    contents = await _studio(client, alice, cosmetics)
    assert len(contents) == 3 and len(fake_llm.calls) == 3
    for content in contents:
        score = content["version"]["quality_score"]
        assert score["method"] == "rules"
        for item in score["criteria"]:
            assert item["score"] == round(item["max"] * item["rule_fraction"], 2)
            assert item["ai_comment"] is None and item["ai_grade"] is None
    version = contents[0]["version"]
    result = await client.post(f"{API}/versions/{version['id']}/analyze", headers=alice)
    assert result.status_code == 502
    history = await client.get(f"{API}/contents/{contents[0]['id']}/versions", headers=alice)
    assert history.json()[0]["quality_score"] == version["quality_score"]


async def test_judge_respects_quota_after_generation(
    client, alice, cosmetics, fake_llm, settings  # noqa: F811
):
    settings("ai_daily_call_limit", 1)
    contents = await _studio(client, alice, cosmetics)
    version = contents[0]["version"]
    assert version["quality_score"]["method"] == "rules"
    result = await client.post(f"{API}/versions/{version['id']}/analyze", headers=alice)
    assert result.status_code == 429 and len(fake_llm.calls) == 1


async def test_judge_timeout_only_affects_its_platform(
    client, alice, cosmetics, fake_llm, settings, monkeypatch  # noqa: F811
):
    original = fake_llm.complete

    async def complete(messages, *args):
        if "analyze" in messages[0]["content"]:
            if "Instagram" in messages[1]["content"]:
                await asyncio.sleep(5)
            fake_llm.queue(_judgments(4, 3, 2))
        return await original(messages, *args)

    monkeypatch.setattr(fake_llm, "complete", complete)
    settings("llm_timeout_seconds", 1.0)
    contents = await _studio(client, alice, cosmetics, platforms=["instagram", "facebook"])
    assert len(contents) == 6
    for item in contents:
        expected = "rules" if item["platform"] == "instagram" else "hybrid"
        assert item["version"]["quality_score"]["method"] == expected
