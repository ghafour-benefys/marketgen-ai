"""Visuel d'un post : rendu, fond par IA, routes et droits d'accès."""

import base64
import io

import httpx
import pytest
from httpx import AsyncClient
from PIL import Image

from app.ai.errors import AIQuotaError
from app.ai.images import (
    SIZES,
    CloudflareImageProvider,
    background_prompt,
    clean_text,
    get_image_provider,
    render_post_image,
)
from app.main import app
from tests.conftest import API, auth_headers, register
from tests.fakes import FakeProvider
from tests.test_account import _count
from tests.test_generation import _batch, _create_brief, _generate, cosmetics  # noqa: F401

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _picture(color=(200, 120, 40), size=(64, 64), fmt="JPEG") -> bytes:
    output = io.BytesIO()
    Image.new("RGB", size, color).save(output, format=fmt)
    return output.getvalue()


def _cloudflare(handler) -> CloudflareImageProvider:
    return CloudflareImageProvider(
        account_id="compte",
        api_token="jeton-de-test",
        model="@cf/black-forest-labs/flux-1-schnell",
        transport=httpx.MockTransport(handler),
    )


# --------------------------------------------------------------------------- #
# Rendu
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("platform", sorted(SIZES))
def test_image_has_the_size_of_its_network(platform: str):
    data = render_post_image(
        hook="La nouvelle récolte est arrivée", cta="Commander", brand_name="Dar Zitoun",
        platform=platform,
    )  # fmt: skip
    assert data.startswith(PNG_SIGNATURE)
    assert Image.open(io.BytesIO(data)).size == SIZES[platform]


def test_arabic_long_and_empty_texts_are_drawn_without_error():
    long_hook = "Une accroche beaucoup trop longue pour tenir sur une image. " * 30
    darija = ("زيت الزيتون ديال دارنا رجع، جرّبوه دابا!", "طلبوه اليوم")
    for hook, cta in (darija, (long_hook, None), ("", "")):
        data = render_post_image(hook=hook, cta=cta, brand_name="Dar Zitoun", platform="instagram")
        assert Image.open(io.BytesIO(data)).size == SIZES["instagram"]


def test_the_same_brand_always_gets_the_same_background_and_brands_differ():
    def corner(brand: str) -> tuple:
        data = render_post_image(hook="Bonjour", cta=None, brand_name=brand, platform="x")
        return Image.open(io.BytesIO(data)).getpixel((1190, 660))

    assert corner("Dar Zitoun") == corner("Dar Zitoun")
    assert corner("Dar Zitoun") != corner("Éclat Atlas")


def test_a_background_picture_is_used_and_an_unreadable_one_is_ignored():
    plain = render_post_image(hook="Bonjour", cta=None, brand_name="Marque", platform="x")
    with_picture = render_post_image(
        hook="Bonjour", cta=None, brand_name="Marque", platform="x", background=_picture()
    )
    broken = render_post_image(
        hook="Bonjour", cta=None, brand_name="Marque", platform="x", background=b"pas une image"
    )
    assert with_picture != plain
    assert broken == plain


def test_pictograms_are_removed_and_the_prompt_forbids_text():
    assert clean_text("Nouveau  🌿✨ sérum\n ici") == "Nouveau sérum ici"
    prompt = background_prompt("Mode & Beauté", "Sérum Éclat", "À l'huile d'argan")
    assert "Sérum Éclat" in prompt and "no text" in prompt and len(prompt) <= 2000


# --------------------------------------------------------------------------- #
# Cloudflare Workers AI
# --------------------------------------------------------------------------- #
async def test_cloudflare_request_and_both_answer_shapes():
    seen: list[httpx.Request] = []
    encoded = base64.b64encode(_picture()).decode()
    answers = iter(
        [
            httpx.Response(200, json={"result": {"image": encoded}, "success": True}),
            httpx.Response(200, json={"image": encoded}),
            httpx.Response(200, content=_picture(), headers={"content-type": "image/jpeg"}),
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return next(answers)

    provider = _cloudflare(handler)
    for _ in range(3):
        result = await provider.generate("un fond")
        assert Image.open(io.BytesIO(result.data)).size == (64, 64)
        assert (result.provider, result.model) == ("cloudflare", provider.model)

    assert str(seen[0].url) == (
        "https://api.cloudflare.com/client/v4/accounts/compte/ai/run/"
        "@cf/black-forest-labs/flux-1-schnell"
    )
    assert seen[0].headers["authorization"] == "Bearer jeton-de-test"
    assert b'"prompt":"un fond"' in seen[0].content.replace(b": ", b":")


async def test_cloudflare_quota_error_is_clear():
    provider = _cloudflare(lambda request: httpx.Response(429, json={"errors": ["limite"]}))
    with pytest.raises(AIQuotaError) as caught:
        await provider.generate("un fond")
    assert "Cloudflare" in caught.value.message


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
async def _content(client: AsyncClient, headers: dict, brand: dict, fake_llm: FakeProvider) -> dict:
    fake_llm.queue(_batch("instagram"))
    brief = await _create_brief(client, headers, brand)
    return (await _generate(client, headers, brief))[0]


async def test_image_is_created_downloaded_and_flagged_in_the_library(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    content = await _content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}/image"
    assert content["has_image"] is False
    assert (await client.get(url, headers=alice)).status_code == 404

    created = await client.post(url, headers=alice)
    assert created.status_code == 200, created.text
    info = created.json()
    assert (info["width"], info["height"]) == SIZES["instagram"]
    assert (info["background"], info["provider"]) == ("template", None)
    assert "Cloudflare" in info["note"] and info["outdated"] is False

    picture = await client.get(url, headers=alice)
    assert picture.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(picture.content)).size == SIZES["instagram"]

    library = await client.get(f"{API}/brands/{cosmetics['id']}/contents", headers=alice)
    flags = {item["id"]: item["has_image"] for item in library.json()}
    assert flags[content["id"]] is True and sum(flags.values()) == 1


async def test_ai_background_is_used_logged_and_replaces_the_previous_image(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    session_factory,
):  # fmt: skip
    content = await _content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}/image"
    prompts: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        prompts.append(request.content)
        return httpx.Response(
            200, json={"result": {"image": base64.b64encode(_picture()).decode()}}
        )

    await client.post(url, json={"background": "template"}, headers=alice)
    app.dependency_overrides[get_image_provider] = lambda: _cloudflare(handler)
    created = (await client.post(url, headers=alice)).json()

    assert (created["background"], created["provider"]) == ("ai", "cloudflare")
    assert "pas une photo de votre produit" in created["note"]
    assert "Sérum Éclat".encode() in prompts[0] or b"S\\u00e9rum" in prompts[0]
    assert await _count(session_factory, "content_images") == 1
    assert await _count(session_factory, "llm_calls WHERE task = 'post_image'") == 1

    # Fond « template » demandé : aucun appel au service d'image.
    await client.post(url, json={"background": "template"}, headers=alice)
    assert len(prompts) == 1


async def test_image_falls_back_to_the_brand_background_when_the_service_fails(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    content = await _content(client, alice, cosmetics, fake_llm)
    app.dependency_overrides[get_image_provider] = lambda: _cloudflare(
        lambda request: httpx.Response(429, json={"errors": ["limite"]})
    )

    created = await client.post(f"{API}/contents/{content['id']}/image", headers=alice)

    assert created.status_code == 200
    assert created.json()["background"] == "template"
    assert "indisponible" in created.json()["note"]


async def test_image_becomes_outdated_when_the_text_changes(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    content = await _content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}"
    await client.post(f"{url}/image", headers=alice)

    edited = await client.patch(
        url, json={"hook": "Nouvelle accroche", "body": "Corps.", "cta": "Voir"}, headers=alice
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["has_image"] is True
    assert (await client.get(f"{url}/image/info", headers=alice)).json()["outdated"] is True

    await client.post(f"{url}/image", headers=alice)
    assert (await client.get(f"{url}/image/info", headers=alice)).json()["outdated"] is False


async def test_images_are_private_and_deleted_with_the_account(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider,  # noqa: F811
    session_factory,
):  # fmt: skip
    content = await _content(client, alice, cosmetics, fake_llm)
    url = f"{API}/contents/{content['id']}/image"
    await client.post(url, headers=alice)

    assert (await client.get(url)).status_code == 401
    bob = auth_headers((await register(client, "bob@example.com", "Bob"))["access_token"])
    assert (await client.get(url, headers=bob)).status_code == 404
    assert (await client.post(url, headers=bob)).status_code == 404

    deleted = await client.post(
        f"{API}/auth/delete-account", json={"password": "MotDePasse!123"}, headers=alice
    )
    assert deleted.status_code in (200, 204), deleted.text
    assert await _count(session_factory, "content_images") == 0
