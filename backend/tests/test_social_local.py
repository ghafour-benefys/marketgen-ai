"""Liaison Meta sur le PC de développement, sans tunnel ni compte externe."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.main import app
from app.modules.social import service
from app.modules.social.meta import InstagramClient, MetaClient
from app.modules.social.setup import social_setup
from app.social_proxy import create_app
from tests.conftest import API
from tests.test_generation import cosmetics  # noqa: F401
from tests.test_social import (
    PAGE,
    FakeInstagram,
    FakeMeta,
    _connect,
    _connect_instagram,
    _content,
    insta,  # noqa: F401
    meta,  # noqa: F401
    public_url,  # noqa: F401
)

ORIGIN = "https://marketgen-tunnel.example.test"


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://tunnel.example.test",
        "https://localhost:8080",
        "https://127.0.0.1",
        "https://[::1]",
        "https://10.1.2.3",
        "https://tunnel.example.test/Reseaux",
        "https://admin:secret@tunnel.example.test",
        "https://tunnel.example.test?token=secret",
        "https://tunnel.example.test/#secret",
        "https://broken.test:notaport",
        "https://example.test\\@localhost",
    ],
)
def test_invalid_tunnel_is_disabled_and_never_echoed(settings, bad_url):
    settings("social_public_url", bad_url)
    result = social_setup(get_settings())
    assert result.local_mode and result.warnings
    assert (
        result.public_api_url
        is result.instagram_redirect_uri
        is result.facebook_redirect_uri
        is None
    )
    assert "SOCIAL_PUBLIC_URL" in result.facebook_missing
    assert "secret" not in result.model_dump_json().lower().replace("app_secret", "")


def test_local_urls_do_not_override_production_or_direct_settings(settings):
    settings("meta_redirect_uri", "http://localhost:8501/Reseaux")
    settings("instagram_redirect_uri", "https://app.example.test/Reseaux")
    settings("public_api_url", "https://api.example.test/")
    settings("social_public_url", "")
    direct = social_setup(get_settings())
    assert not direct.local_mode and direct.public_api_url == "https://api.example.test"
    assert direct.facebook_redirect_uri == "http://localhost:8501/Reseaux"
    assert direct.instagram_redirect_uri == "https://app.example.test/Reseaux"
    settings("environment", "production")
    settings("social_public_url", ORIGIN)
    assert social_setup(get_settings()).public_api_url is None


@pytest.mark.parametrize("network", ["facebook", "instagram"])
async def test_local_relay_round_trip_and_public_jpeg(
    client,
    alice,
    cosmetics,  # noqa: F811
    fake_llm,
    network,
    settings,
):
    settings("social_public_url", ORIGIN + "/")
    settings("meta_login_config_id", "cfg-local")
    for prefix in ("meta", "instagram"):
        settings(prefix + "_app_id", "client-id")
        settings(prefix + "_app_secret", "private-value")
    service._cached_client.cache_clear()
    service._cached_instagram.cache_clear()
    try:
        real = (
            service.get_meta_client() if network == "facebook" else service.get_instagram_client()
        )
        assert real.redirect_uri == ORIGIN + "/Reseaux"
        query = parse_qs(urlsplit(real.login_url("state")).query)
        if network == "facebook":
            assert query["config_id"] == ["cfg-local"] and "scope" not in query
        else:
            assert "config_id" not in query and "scope" in query
        fake = FakeMeta() if network == "facebook" else FakeInstagram()
        cls = MetaClient if network == "facebook" else InstagramClient
        social = cls(
            app_id=real.app_id,
            app_secret=real.app_secret,
            redirect_uri=real.redirect_uri,
            transport=httpx.MockTransport(fake),
            poll_interval=0,
        )
        provider = (
            service.get_meta_client if network == "facebook" else service.get_instagram_client
        )
        app.dependency_overrides[provider] = lambda: social
        url = f"{API}/brands/{cosmetics['id']}/social"
        status = await client.get(url, headers=alice)
        setup = status.json()["setup"]
        assert "private-value" not in status.text and "client-id" not in status.text
        assert setup["local_mode"] and setup["public_api_url"] == ORIGIN
        assert setup["facebook_missing"] == setup["instagram_missing"] == []
        link = await client.get(f"{url}/connect-url", params={"network": network}, headers=alice)
        query = parse_qs(urlsplit(link.json()["url"]).query)
        assert query["redirect_uri"] == [setup[f"{network}_redirect_uri"]]
        relay = create_app(transport=httpx.ASGITransport(app=app))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=relay), base_url=ORIGIN
        ) as browser:
            result = await browser.get(
                "/Reseaux", params={"state": query["state"][0], "code": "abc+123"}
            )
            target = urlsplit(result.headers["location"])
            assert result.status_code == 303 and target.netloc == "localhost:8501"
            callback = {key: values[0] for key, values in parse_qs(target.query).items()}
            logged_in = await client.post(f"{API}/social/callback", headers=alice, json=callback)
            assert logged_in.status_code == 200, logged_in.text
            assert logged_in.json()["status"][network]["available"]
            assert "private-value" not in logged_in.text
            content = await _content(client, alice, cosmetics, fake_llm, platform="instagram")
            base = f"{API}/contents/{content['id']}"
            image = (await client.post(f"{base}/image", headers=alice)).json()
            published = await client.post(
                f"{base}/publish",
                headers=alice,
                json={
                    "version_id": content["version"]["id"],
                    "image_created_at": image["created_at"],
                },
            )
            assert published.status_code == 200, published.text
            form = next(r for r in fake.requests if r.url.path.endswith("/media"))
            signed = parse_qs(form.content)[b"image_url"][0].decode()
            assert signed.startswith(ORIGIN + "/api/v1/public/images/")
            jpeg = await browser.get(signed)
            assert jpeg.headers["content-type"] == "image/jpeg" and jpeg.content.startswith(
                b"\xff\xd8"
            )
            assert (await browser.head(signed)).status_code == 200
            assert (await browser.get(url)).status_code == 404
            await client.post(f"{base}/image", headers=alice)
            assert (await browser.get(signed)).status_code == 404
            stale = await client.post(
                f"{base}/publish", headers=alice, json={"image_created_at": image["created_at"]}
            )
            assert stale.status_code == 409 and "visuel" in stale.json()["detail"]
        await social._client.aclose()
        await real._client.aclose()
    finally:
        service._cached_client.cache_clear()
        service._cached_instagram.cache_clear()


async def test_missing_page_token_and_page_listing_failure_do_not_break_instagram(
    client,
    alice,
    cosmetics,  # noqa: F811
    meta,  # noqa: F811
    insta,  # noqa: F811
    public_url,  # noqa: F811
    session_factory,
):
    await _connect_instagram(client, alice, cosmetics)
    meta.pages = [PAGE, {"id": "222", "name": "Page sans accès"}]
    result = await _connect(client, alice, cosmetics)
    assert result["status"]["page_name"] == PAGE["name"]
    meta.pages.append({"id": "333", "access_token": "page-test", "name": "Autre Page"})
    assert len((await _connect(client, alice, cosmetics))["status"]["pages"]) == 2
    url = f"{API}/brands/{cosmetics['id']}/social"
    meta.fail["me/accounts"] = {"code": 190, "message": "Expired"}
    status = (await client.get(url, headers=alice)).json()
    assert status["instagram"]["available"] and not status["facebook"]["available"]
    assert "indisponibles" in status["facebook"]["reason"]
    async with session_factory() as db:
        await db.execute(
            text("UPDATE social_accounts SET ig_token_expires_at=now()-interval '1 hour'")
        )
        await db.commit()
    expired = (await client.get(url, headers=alice)).json()
    assert not expired["instagram"]["available"]
    assert "Reconnectez" in expired["instagram"]["reason"]


async def test_publish_protects_the_reviewed_version_and_old_image(
    client,
    alice,
    cosmetics,  # noqa: F811
    fake_llm,
    meta,  # noqa: F811
):
    await _connect(client, alice, cosmetics)
    content = await _content(client, alice, cosmetics, fake_llm)
    base = f"{API}/contents/{content['id']}"
    await client.post(f"{base}/image", headers=alice)
    changed = await client.patch(base, headers=alice, json={"hook": "Une autre accroche"})
    first = {"version_id": content["version"]["id"]}
    current = {"version_id": changed.json()["version"]["id"]}
    url = f"{base}/publish"
    assert (await client.post(url, headers=alice, json=first)).status_code == 409
    assert (await client.post(url, headers=alice, json=current)).status_code == 409
    assert "111/photos" not in meta.paths()
    confirmed = await client.post(
        url, headers=alice, json={**current, "confirm_outdated_image": True}
    )
    assert confirmed.status_code == 200 and meta.paths().count("111/photos") == 1
