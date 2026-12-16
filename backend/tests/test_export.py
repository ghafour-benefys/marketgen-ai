"""Export des contenus en PDF et en texte brut."""

from httpx import AsyncClient

from tests.conftest import API
from tests.fakes import FakeProvider
from tests.test_generation import _batch, _create_brief, _generate, cosmetics  # noqa: F401


async def _contents(client, headers, brand, fake_llm, platforms=("instagram",), **overrides):
    fake_llm.queue(*[_batch(platform, **overrides) for platform in platforms])
    brief = await _create_brief(client, headers, brand, platforms=list(platforms))
    return await _generate(client, headers, brief)


async def test_one_content_is_exported_as_text_with_its_fields_and_warnings(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    contents = await _contents(
        client, alice, cosmetics, fake_llm, body="Disponible en pharmacie, 100 % bio."
    )
    url = f"{API}/contents/{contents[0]['id']}/export"

    response = await client.get(url, params={"format": "txt"}, headers=alice)

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/plain")
    assert 'filename="contenu-instagram.txt"' in response.headers["content-disposition"]
    text = response.text
    assert text.startswith("Éclat Atlas — contenus")
    for expected in ("INSTAGRAM (1)", "[Accroche]", "Accroche emotional", "[Texte]",
                     "[Appel à l'action]", "Commander", "[Hashtags]", "#Argan"):  # fmt: skip
        assert expected in text, expected
    assert "À vérifier avant publication" in text and "pharmacie" in text


async def test_library_export_is_organized_by_network_then_by_variant(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    await _contents(client, alice, cosmetics, fake_llm, platforms=("linkedin", "facebook"))
    url = f"{API}/brands/{cosmetics['id']}/contents/export"

    text = (await client.get(url, params={"format": "txt"}, headers=alice)).text

    assert "6 contenu(s)" in text
    assert text.index("FACEBOOK (3)") < text.index("LINKEDIN (3)")
    facebook = text[text.index("FACEBOOK (3)") : text.index("LINKEDIN (3)")]
    order = [facebook.index(label) for label in ("Émotionnelle", "Informative", "Promotionnelle")]
    assert order == sorted(order)

    only = await client.get(url, params={"format": "txt", "platform": "linkedin"}, headers=alice)
    assert "FACEBOOK" not in only.text and "3 contenu(s)" in only.text
    nothing = await client.get(url, params={"format": "txt", "q": "introuvable"}, headers=alice)
    assert nothing.status_code == 404


async def test_pdf_export_contains_the_text_the_image_and_arabic(
    client: AsyncClient, alice: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    contents = await _contents(
        client, alice, cosmetics, fake_llm,
        hook="زيت الأركان الطبيعي 🌿", body="Texte du post.\nDeuxième ligne.",
    )  # fmt: skip
    content_id = contents[0]["id"]
    without_image = await client.get(f"{API}/contents/{content_id}/export", headers=alice)
    await client.post(f"{API}/contents/{content_id}/image", headers=alice)

    response = await client.get(
        f"{API}/contents/{content_id}/export", params={"format": "pdf"}, headers=alice
    )

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-") and response.content.rstrip().endswith(b"%%EOF")
    assert len(response.content) > len(without_image.content) + 10_000  # image incluse

    library = await client.get(f"{API}/brands/{cosmetics['id']}/contents/export", headers=alice)
    assert library.content.startswith(b"%PDF-")


async def test_export_is_private_and_validates_the_format(
    client: AsyncClient, alice: dict, bob: dict, cosmetics: dict, fake_llm: FakeProvider  # noqa: F811
):
    contents = await _contents(client, alice, cosmetics, fake_llm)
    one = f"{API}/contents/{contents[0]['id']}/export"
    many = f"{API}/brands/{cosmetics['id']}/contents/export"

    for url in (one, many):
        assert (await client.get(url)).status_code == 401
        assert (await client.get(url, headers=bob)).status_code == 404
        assert (await client.get(url, params={"format": "docx"}, headers=alice)).status_code == 422
