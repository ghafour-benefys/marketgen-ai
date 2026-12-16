"""M8 — calendrier éditorial : planification et statuts."""

from datetime import datetime

from httpx import AsyncClient

from tests.conftest import API
from tests.fakes import FakeProvider
from tests.test_generation import _batch, _create_brief, _generate, cosmetics  # noqa: F401

WHEN = "2027-01-12T09:30:00+01:00"


async def _contents(client, headers, brand, fake_llm) -> list[dict]:
    fake_llm.queue(_batch("instagram"))
    brief = await _create_brief(client, headers, brand)
    return await _generate(client, headers, brief)


async def _plan(client, headers, brand, content, when=WHEN, **extra) -> dict:
    response = await client.post(
        f"{API}/brands/{brand['id']}/calendar",
        json={"content_id": content["id"], "scheduled_at": when, **extra},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_a_content_is_planned_as_a_draft_with_a_default_pillar(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    contents = await _contents(client, alice, cosmetics, fake_llm)
    by_variant = {content["variant_type"]: content for content in contents}

    entry = await _plan(client, alice, cosmetics, by_variant["promotional"])

    assert entry["status"] == "draft" and entry["next_statuses"] == ["validated"]
    assert (entry["platform"], entry["pillar"]) == ("instagram", "promo")
    assert entry["title"] == "Accroche promotional" and entry["has_image"] is False
    planned = datetime.fromisoformat(entry["scheduled_at"])
    assert planned == datetime.fromisoformat(WHEN) and planned.tzinfo is not None

    chosen = await _plan(client, alice, cosmetics, by_variant["emotional"], pillar="educational")
    assert chosen["pillar"] == "educational"


async def test_calendar_is_listed_by_date_and_filtered_by_period(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    contents = await _contents(client, alice, cosmetics, fake_llm)
    await _plan(client, alice, cosmetics, contents[0], "2027-02-03T10:00:00+00:00")
    await _plan(client, alice, cosmetics, contents[1], "2027-01-20T10:00:00+00:00")
    await _plan(client, alice, cosmetics, contents[2], "2027-01-05T10:00:00+00:00")
    url = f"{API}/brands/{cosmetics['id']}/calendar"

    everything = (await client.get(url, headers=alice)).json()
    days = [
        datetime.fromisoformat(entry["scheduled_at"]).date().isoformat() for entry in everything
    ]
    assert days == ["2027-01-05", "2027-01-20", "2027-02-03"]

    january = await client.get(
        url,
        params={"from": "2027-01-01T00:00:00+00:00", "to": "2027-02-01T00:00:00+00:00"},
        headers=alice,
    )
    assert len(january.json()) == 2


async def test_a_draft_must_be_validated_before_it_is_scheduled_or_published(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    contents = await _contents(client, alice, cosmetics, fake_llm)
    entry = await _plan(client, alice, cosmetics, contents[0])
    url = f"{API}/calendar/{entry['id']}"

    for target in ("scheduled", "published"):
        refused = await client.patch(url, json={"status": target}, headers=alice)
        assert refused.status_code == 409 and "Validez d'abord" in refused.json()["detail"]

    for target, following in (
        ("validated", ["scheduled", "draft"]),
        ("scheduled", ["published", "validated", "draft"]),
        ("published", ["scheduled"]),
    ):
        moved = await client.patch(url, json={"status": target}, headers=alice)
        assert moved.status_code == 200, moved.text
        assert moved.json()["status"] == target and moved.json()["next_statuses"] == following
    assert moved.json()["published_at"] is not None

    back = await client.patch(url, json={"status": "draft"}, headers=alice)
    assert back.status_code == 409

    home = await client.get(f"{API}/auth/me", headers=alice)
    assert home.status_code == 200


async def test_an_entry_can_be_moved_and_deleted(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    contents = await _contents(client, alice, cosmetics, fake_llm)
    entry = await _plan(client, alice, cosmetics, contents[0])
    url = f"{API}/calendar/{entry['id']}"

    moved = await client.patch(
        url, json={"scheduled_at": "2027-03-01T18:00:00+00:00", "pillar": "engaging"}, headers=alice
    )
    assert datetime.fromisoformat(moved.json()["scheduled_at"]) == datetime.fromisoformat(
        "2027-03-01T18:00:00+00:00"
    )
    assert (moved.json()["pillar"], moved.json()["status"]) == ("engaging", "draft")

    naive = await client.patch(url, json={"scheduled_at": "2027-03-01T18:00:00"}, headers=alice)
    assert naive.status_code == 422

    assert (await client.delete(url, headers=alice)).status_code == 204
    listing = await client.get(f"{API}/brands/{cosmetics['id']}/calendar", headers=alice)
    assert listing.json() == []


async def test_calendar_is_private_and_follows_the_content(
    client: AsyncClient, alice: dict, bob: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    contents = await _contents(client, alice, cosmetics, fake_llm)
    entry = await _plan(client, alice, cosmetics, contents[0])
    brand_url = f"{API}/brands/{cosmetics['id']}/calendar"
    entry_url = f"{API}/calendar/{entry['id']}"

    assert (await client.get(brand_url)).status_code == 401
    assert (await client.get(brand_url, headers=bob)).status_code == 404
    validate = {"status": "validated"}
    assert (await client.patch(entry_url, json=validate, headers=bob)).status_code == 404
    assert (await client.delete(entry_url, headers=bob)).status_code == 404
    stranger = await client.post(
        brand_url,
        json={"content_id": "00000000-0000-0000-0000-000000000000", "scheduled_at": WHEN},
        headers=alice,
    )
    assert stranger.status_code == 404

    # Supprimer la marque emporte ses contenus et leurs entrées de calendrier.
    removed = await client.delete(f"{API}/brands/{cosmetics['id']}", headers=alice)
    assert removed.status_code == 204
    assert (await client.patch(entry_url, json=validate, headers=alice)).status_code == 404
