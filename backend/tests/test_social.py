"""Liaison Facebook / Instagram et publication directe, face à un faux serveur Meta."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.main import app
from app.modules.social.meta import SCOPES, MetaClient
from app.modules.social.service import get_meta_client
from tests.conftest import API
from tests.fakes import FakeProvider
from tests.test_generation import _batch, _create_brief, _generate, cosmetics  # noqa: F401

REDIRECT = "http://localhost:8501/Reseaux"
PAGE = {
    "id": "111",
    "name": "Éclat Atlas",
    "access_token": "jeton-page-secret",
    "instagram_business_account": {"id": "999", "username": "eclat.atlas"},
}


class FakeMeta:
    """Répond comme l'API Graph et garde la trace des appels reçus."""

    def __init__(self, pages: list[dict] | None = None) -> None:
        self.pages = [PAGE] if pages is None else pages
        self.requests: list[httpx.Request] = []
        self.fail: dict[str, dict] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.split("/", 2)[2]  # sans la version
        for fragment, error in self.fail.items():
            if fragment in path:
                return httpx.Response(400, json={"error": error})
        if path == "oauth/access_token":
            exchange = "fb_exchange_token" in request.url.params
            token = "jeton-long-secret" if exchange else "jeton-court"
            return httpx.Response(200, json={"access_token": token, "expires_in": 5_184_000})
        if path == "me/accounts":
            return httpx.Response(200, json={"data": self.pages})
        if path == "me/permissions":
            return httpx.Response(200, json={"success": True})
        if path.endswith("/photos"):
            return httpx.Response(200, json={"id": "photo1", "post_id": "111_222"})
        if path.endswith("/feed"):
            return httpx.Response(200, json={"id": "111_333"})
        if path.endswith("/media"):
            return httpx.Response(200, json={"id": "conteneur1"})
        if path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "media1"})
        if path == "conteneur1":
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if path == "media1":
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/p/abc/"})
        return httpx.Response(404, json={"error": {"message": f"inconnu : {path}"}})

    def paths(self) -> list[str]:
        return [request.url.path.split("/", 2)[2] for request in self.requests]


@pytest.fixture
def meta() -> FakeMeta:
    fake = FakeMeta()
    client = MetaClient(
        app_id="app-id", app_secret="app-secret", redirect_uri=REDIRECT,
        transport=httpx.MockTransport(fake), poll_interval=0,
    )  # fmt: skip
    app.dependency_overrides[get_meta_client] = lambda: client
    return fake


@pytest.fixture
def public_url(monkeypatch):
    monkeypatch.setattr(get_settings(), "public_api_url", "https://api.exemple.test")


async def _connect(client: AsyncClient, headers: dict, brand: dict) -> dict:
    link = await client.get(f"{API}/brands/{brand['id']}/social/connect-url", headers=headers)
    assert link.status_code == 200, link.text
    state = parse_qs(urlparse(link.json()["url"]).query)["state"][0]
    done = await client.post(
        f"{API}/social/callback", json={"code": "code-facebook", "state": state}, headers=headers
    )
    assert done.status_code == 200, done.text
    return done.json()


async def _content(client, headers, brand, fake_llm, platform="facebook", **overrides) -> dict:
    fake_llm.queue(_batch(platform, **overrides))
    brief = await _create_brief(client, headers, brand, platforms=[platform])
    return (await _generate(client, headers, brief))[0]


# --------------------------------------------------------------------------- #
# Liaison
# --------------------------------------------------------------------------- #
async def test_without_a_meta_app_nothing_is_offered(
    client: AsyncClient, alice: dict, cosmetics: dict  # noqa: F811
):
    status = (await client.get(f"{API}/brands/{cosmetics['id']}/social", headers=alice)).json()
    assert (status["configured"], status["connected"]) == (False, False)
    assert "META_APP_ID" in status["facebook"]["reason"]

    link = await client.get(f"{API}/brands/{cosmetics['id']}/social/connect-url", headers=alice)
    assert link.status_code == 503


async def test_connect_url_asks_facebook_for_the_publishing_permissions(
    client: AsyncClient, alice: dict, cosmetics: dict, meta: FakeMeta  # noqa: F811
):
    link = await client.get(f"{API}/brands/{cosmetics['id']}/social/connect-url", headers=alice)
    url = urlparse(link.json()["url"])
    query = parse_qs(url.query)

    assert (url.netloc, url.path) == ("www.facebook.com", "/v26.0/dialog/oauth")
    assert query["client_id"] == ["app-id"] and query["redirect_uri"] == [REDIRECT]
    assert query["scope"] == [",".join(SCOPES)] and query["response_type"] == ["code"]
    assert "app-secret" not in link.text


async def test_connection_stores_encrypted_tokens_and_selects_the_only_page(
    client: AsyncClient, alice: dict, cosmetics: dict, meta: FakeMeta, session_factory  # noqa: F811
):
    result = await _connect(client, alice, cosmetics)

    assert result["brand_id"] == cosmetics["id"]
    status = result["status"]
    assert (status["connected"], status["page_name"]) == (True, "Éclat Atlas")
    assert status["instagram_username"] == "eclat.atlas" and status["pages"] == []
    assert status["facebook"] == {"available": True, "account": "Éclat Atlas", "reason": None}
    # Instagram est relié, mais sans adresse publique l'image n'est pas téléchargeable.
    assert status["instagram"]["available"] is False
    assert "PUBLIC_API_URL" in status["instagram"]["reason"]
    assert "jeton" not in str(result)  # aucun jeton ne revient au navigateur

    assert meta.paths()[:3] == ["oauth/access_token", "oauth/access_token", "me/accounts"]
    assert meta.requests[0].url.params["code"] == "code-facebook"
    async with session_factory() as session:
        row = (
            await session.execute(text("SELECT user_token, page_token FROM social_accounts"))
        ).one()
    assert "jeton" not in row.user_token and "jeton" not in row.page_token


async def test_with_several_pages_the_user_chooses_one(
    client: AsyncClient, alice: dict, cosmetics: dict, meta: FakeMeta  # noqa: F811
):
    other = {"id": "222", "name": "Autre Page", "access_token": "jeton-autre"}
    meta.pages = [PAGE, other]

    status = (await _connect(client, alice, cosmetics))["status"]
    assert status["page_name"] is None and status["facebook"]["available"] is False
    assert [page["name"] for page in status["pages"]] == ["Éclat Atlas", "Autre Page"]

    url = f"{API}/brands/{cosmetics['id']}/social"
    listed = (await client.get(url, headers=alice)).json()
    assert len(listed["pages"]) == 2

    unknown = await client.post(f"{url}/page", json={"page_id": "000"}, headers=alice)
    assert unknown.status_code == 404
    chosen = await client.post(f"{url}/page", json={"page_id": "222"}, headers=alice)
    assert chosen.json()["page_name"] == "Autre Page"
    assert chosen.json()["instagram"]["available"] is False
    assert "Aucun compte Instagram professionnel" in chosen.json()["instagram"]["reason"]


async def test_callback_refuses_a_forged_state_another_user_and_no_page(
    client: AsyncClient, alice: dict, bob: dict, cosmetics: dict, meta: FakeMeta  # noqa: F811
):
    link = await client.get(f"{API}/brands/{cosmetics['id']}/social/connect-url", headers=alice)
    state = parse_qs(urlparse(link.json()["url"]).query)["state"][0]
    url = f"{API}/social/callback"

    forged = await client.post(url, json={"code": "c", "state": "faux.etat.signe"}, headers=alice)
    assert forged.status_code == 400
    stolen = await client.post(url, json={"code": "c", "state": state}, headers=bob)
    assert stolen.status_code == 403
    assert meta.requests == []  # aucun code n'a été échangé

    meta.pages = []
    empty = await client.post(url, json={"code": "c", "state": state}, headers=alice)
    assert empty.status_code == 409 and "Aucune Page Facebook" in empty.json()["detail"]


async def test_disconnect_revokes_the_permissions_and_forgets_the_account(
    client: AsyncClient, alice: dict, cosmetics: dict, meta: FakeMeta  # noqa: F811
):
    await _connect(client, alice, cosmetics)
    url = f"{API}/brands/{cosmetics['id']}/social"

    assert (await client.delete(url, headers=alice)).status_code == 204
    assert meta.requests[-1].method == "DELETE" and meta.paths()[-1] == "me/permissions"
    assert (await client.get(url, headers=alice)).json()["connected"] is False


# --------------------------------------------------------------------------- #
# Publication
# --------------------------------------------------------------------------- #
async def test_facebook_post_is_published_with_its_image_and_recorded(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    meta: FakeMeta,
):  # fmt: skip
    await _connect(client, alice, cosmetics)
    content = await _content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}"

    text_only = await client.post(f"{url}/publish", headers=alice)
    assert text_only.status_code == 200, text_only.text
    assert meta.paths()[-1] == "111/feed"
    assert b"Accroche+emotional" in meta.requests[-1].content
    assert b"jeton-page-secret" in meta.requests[-1].content

    await client.post(f"{url}/image", headers=alice)
    with_image = await client.post(f"{url}/publish", headers=alice)
    publication = with_image.json()
    assert meta.paths()[-1] == "111/photos"
    assert b"\x89PNG" in meta.requests[-1].content
    assert (publication["status"], publication["external_id"]) == ("published", "111_222")
    assert publication["permalink"] == "https://www.facebook.com/111_222"

    history = (await client.get(f"{url}/publications", headers=alice)).json()
    assert [item["status"] for item in history] == ["published", "published"]


async def test_instagram_post_needs_an_image_and_a_public_address(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    meta: FakeMeta, monkeypatch,
):  # fmt: skip
    await _connect(client, alice, cosmetics)
    content = await _content(client, alice, cosmetics, fake_llm, platform="instagram")
    url = f"{API}/contents/{content['id']}"

    no_address = await client.post(f"{url}/publish", headers=alice)
    assert no_address.status_code == 409 and "PUBLIC_API_URL" in no_address.json()["detail"]

    monkeypatch.setattr(get_settings(), "public_api_url", "https://api.exemple.test")
    no_image = await client.post(f"{url}/publish", headers=alice)
    assert no_image.status_code == 409 and "exige une image" in no_image.json()["detail"]
    assert not any(path.endswith("/media") for path in meta.paths())


async def test_instagram_post_is_published_through_a_signed_public_image_link(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    meta: FakeMeta, public_url,
):  # fmt: skip
    await _connect(client, alice, cosmetics)
    content = await _content(client, alice, cosmetics, fake_llm, platform="instagram")
    url = f"{API}/contents/{content['id']}"
    await client.post(f"{url}/image", headers=alice)

    published = await client.post(f"{url}/publish", headers=alice)

    assert published.status_code == 200, published.text
    assert meta.paths()[-4:] == ["999/media", "conteneur1", "999/media_publish", "media1"]
    assert published.json()["external_id"] == "media1"
    assert published.json()["permalink"] == "https://www.instagram.com/p/abc/"

    form = parse_qs(next(r for r in meta.requests if r.url.path.endswith("/999/media")).content)
    image_url = form[b"image_url"][0].decode()
    assert image_url.startswith("https://api.exemple.test/api/v1/public/images/")
    assert form[b"caption"][0].decode().startswith("Accroche emotional")

    # Le lien signé sert l'image sans connexion ; un lien falsifié est refusé.
    public = await client.get(urlparse(image_url).path)
    assert public.status_code == 200 and public.content.startswith(b"\x89PNG")
    assert (await client.get(f"{API}/public/images/faux.jeton.signe.png")).status_code == 400


async def test_warnings_must_be_confirmed_before_publishing(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    meta: FakeMeta,
):  # fmt: skip
    await _connect(client, alice, cosmetics)
    content = await _content(
        client, alice, cosmetics, fake_llm, body="Disponible en pharmacie, 100 % bio."
    )
    url = f"{API}/contents/{content['id']}/publish"

    refused = await client.post(url, headers=alice)
    assert refused.status_code == 409 and "À vérifier avant publication" in refused.json()["detail"]
    assert "111/feed" not in meta.paths()

    confirmed = await client.post(url, json={"confirm_warnings": True}, headers=alice)
    assert confirmed.status_code == 200 and meta.paths()[-1] == "111/feed"


async def test_a_refusal_from_meta_is_reported_and_recorded(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    meta: FakeMeta,
):  # fmt: skip
    await _connect(client, alice, cosmetics)
    content = await _content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}"

    meta.fail["/feed"] = {"message": "(#200) Permissions error", "code": 200}
    refused = await client.post(f"{url}/publish", headers=alice)
    assert refused.status_code == 502 and "Permissions error" in refused.json()["detail"]

    meta.fail["/feed"] = {"message": "Session has expired", "code": 190}
    expired = await client.post(f"{url}/publish", headers=alice)
    assert expired.status_code == 409 and "Reconnectez" in expired.json()["detail"]

    history = (await client.get(f"{url}/publications", headers=alice)).json()
    assert [item["status"] for item in history] == ["failed", "failed"]
    assert "jeton" not in str(history)


async def test_publishing_marks_the_scheduled_calendar_entry_as_published(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    meta: FakeMeta,
):  # fmt: skip
    await _connect(client, alice, cosmetics)
    content = await _content(client, alice, cosmetics, fake_llm)
    calendar = f"{API}/brands/{cosmetics['id']}/calendar"
    entry = (
        await client.post(
            calendar,
            json={"content_id": content["id"], "scheduled_at": "2027-01-12T09:30:00+01:00"},
            headers=alice,
        )
    ).json()
    for target in ("validated", "scheduled"):
        await client.patch(f"{API}/calendar/{entry['id']}", json={"status": target}, headers=alice)

    await client.post(f"{API}/contents/{content['id']}/publish", headers=alice)

    after = (await client.get(calendar, headers=alice)).json()[0]
    assert after["status"] == "published" and after["published_at"] is not None


async def test_publishing_is_refused_for_other_networks_other_users_and_unlinked_brands(
    client: AsyncClient, alice: dict, bob: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    meta: FakeMeta,
):  # fmt: skip
    content = await _content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}/publish"

    assert (await client.post(url)).status_code == 401
    assert (await client.post(url, headers=bob)).status_code == 404
    unlinked = await client.post(url, headers=alice)
    assert unlinked.status_code == 409 and "Aucun compte relié" in unlinked.json()["detail"]

    linkedin = await _content(client, alice, cosmetics, fake_llm, platform="linkedin")
    other = await client.post(f"{API}/contents/{linkedin['id']}/publish", headers=alice)
    assert other.status_code == 422
    assert meta.requests == []
