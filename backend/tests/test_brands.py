import uuid

from httpx import AsyncClient

from tests.conftest import API

BRANDS = f"{API}/brands"


async def _create_brand(client: AsyncClient, headers: dict, payload: dict) -> dict:
    response = await client.post(BRANDS, json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# CRUD marque
# --------------------------------------------------------------------------- #
async def test_brand_crud(client: AsyncClient, alice: dict, brand_payload: dict):
    created = await _create_brand(client, alice, brand_payload)
    brand_url = f"{BRANDS}/{created['id']}"
    assert created["name"] == "Atlas Café"
    assert created["tone"] == "emotionnel"
    assert created["languages"] == ["fr", "darija"]
    assert created["objectives"] == ["notoriete", "engagement"]
    assert created["brand_guidelines"]["colors"]["primary"] == "#6366F1"
    assert created["brand_guidelines"]["words_to_avoid"] == ["industriel"]
    assert created["brand_brief"] is None

    listed = await client.get(BRANDS, headers=alice)
    assert [brand["id"] for brand in listed.json()] == [created["id"]]

    fetched = await client.get(brand_url, headers=alice)
    assert fetched.status_code == 200
    assert fetched.json() == created

    patched = await client.patch(
        brand_url, json={"name": "Atlas Coffee", "tone": "commercial"}, headers=alice
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Atlas Coffee"
    assert patched.json()["tone"] == "commercial"
    assert patched.json()["sector"] == created["sector"]  # champs non envoyés inchangés

    deleted = await client.delete(brand_url, headers=alice)
    assert deleted.status_code == 204
    assert (await client.get(brand_url, headers=alice)).status_code == 404
    assert (await client.get(BRANDS, headers=alice)).json() == []


async def test_create_brand_with_audience_from_wizard(
    client: AsyncClient, alice: dict, brand_payload: dict
):
    brand_payload["audiences"] = [
        {
            "label": "Jeunes actifs urbains",
            "age_min": 25,
            "age_max": 40,
            "interests": ["café", " café ", "", "coworking"],
            "needs": ["qualité"],
        }
    ]
    brand = await _create_brand(client, alice, brand_payload)

    audiences = (await client.get(f"{BRANDS}/{brand['id']}/audiences", headers=alice)).json()

    assert len(audiences) == 1
    assert audiences[0]["label"] == "Jeunes actifs urbains"
    assert audiences[0]["interests"] == ["café", "coworking"]  # nettoyé et dédoublonné


async def test_brand_validation(client: AsyncClient, alice: dict, brand_payload: dict):
    for field, value in [
        ("tone", "agressif"),
        ("languages", ["klingon"]),
        ("languages", []),
        ("objectives", ["viralite"]),
        ("name", ""),
    ]:
        response = await client.post(BRANDS, json={**brand_payload, field: value}, headers=alice)
        assert response.status_code == 422, f"{field}={value!r}"


async def test_brands_require_authentication(client: AsyncClient, brand_payload: dict):
    assert (await client.get(BRANDS)).status_code == 401
    assert (await client.post(BRANDS, json=brand_payload)).status_code == 401


# --------------------------------------------------------------------------- #
# Accès croisé : B ne voit jamais les données de A
# --------------------------------------------------------------------------- #
async def test_cross_user_access_returns_404(
    client: AsyncClient, alice: dict, bob: dict, brand_payload: dict
):
    brand = await _create_brand(client, alice, brand_payload)
    brand_url = f"{BRANDS}/{brand['id']}"
    audience = (
        await client.post(f"{brand_url}/audiences", json={"label": "Étudiants"}, headers=alice)
    ).json()
    product = (
        await client.post(f"{brand_url}/products", json={"name": "Espresso"}, headers=alice)
    ).json()

    attempts = [
        ("GET", brand_url, None),
        ("PATCH", brand_url, {"name": "Piraté"}),
        ("DELETE", brand_url, None),
        ("GET", f"{brand_url}/audiences", None),
        ("POST", f"{brand_url}/audiences", {"label": "Intrus"}),
        ("PATCH", f"{brand_url}/audiences/{audience['id']}", {"label": "Intrus"}),
        ("DELETE", f"{brand_url}/audiences/{audience['id']}", None),
        ("GET", f"{brand_url}/products", None),
        ("POST", f"{brand_url}/products", {"name": "Intrus"}),
        ("PATCH", f"{brand_url}/products/{product['id']}", {"name": "Intrus"}),
        ("DELETE", f"{brand_url}/products/{product['id']}", None),
    ]
    for method, url, body in attempts:
        response = await client.request(method, url, json=body, headers=bob)
        assert response.status_code == 404, f"{method} {url}"

    assert (await client.get(BRANDS, headers=bob)).json() == []
    # Rien n'a été modifié ni supprimé côté A.
    untouched = await client.get(brand_url, headers=alice)
    assert untouched.status_code == 200
    assert untouched.json()["name"] == "Atlas Café"
    assert len((await client.get(f"{brand_url}/audiences", headers=alice)).json()) == 1
    assert len((await client.get(f"{brand_url}/products", headers=alice)).json()) == 1


async def test_sub_resource_of_another_brand_is_not_reachable(
    client: AsyncClient, alice: dict, brand_payload: dict
):
    first = await _create_brand(client, alice, brand_payload)
    second = await _create_brand(client, alice, {**brand_payload, "name": "Seconde marque"})
    product = (
        await client.post(
            f"{BRANDS}/{first['id']}/products", json={"name": "Espresso"}, headers=alice
        )
    ).json()

    wrong_brand = await client.get(
        f"{BRANDS}/{second['id']}/products/{product['id']}", headers=alice
    )
    assert wrong_brand.status_code == 404


async def test_unknown_brand_returns_404(client: AsyncClient, alice: dict):
    assert (await client.get(f"{BRANDS}/{uuid.uuid4()}", headers=alice)).status_code == 404


# --------------------------------------------------------------------------- #
# Audiences et produits
# --------------------------------------------------------------------------- #
async def test_audience_crud(client: AsyncClient, alice: dict, brand_payload: dict):
    brand = await _create_brand(client, alice, brand_payload)
    base = f"{BRANDS}/{brand['id']}/audiences"

    created = await client.post(
        base,
        json={"label": "Parents", "age_min": 30, "age_max": 50, "interests": ["famille"]},
        headers=alice,
    )
    assert created.status_code == 201
    audience = created.json()
    url = f"{base}/{audience['id']}"

    assert (await client.get(url, headers=alice)).json() == audience

    patched = await client.patch(url, json={"age_max": 55, "needs": ["temps"]}, headers=alice)
    assert patched.status_code == 200
    assert patched.json()["age_max"] == 55
    assert patched.json()["needs"] == ["temps"]
    assert patched.json()["label"] == "Parents"

    assert (await client.delete(url, headers=alice)).status_code == 204
    assert (await client.get(url, headers=alice)).status_code == 404
    assert (await client.get(base, headers=alice)).json() == []


async def test_audience_age_range_is_validated(
    client: AsyncClient, alice: dict, brand_payload: dict
):
    brand = await _create_brand(client, alice, brand_payload)
    base = f"{BRANDS}/{brand['id']}/audiences"

    inverted = await client.post(
        base, json={"label": "Incohérent", "age_min": 50, "age_max": 20}, headers=alice
    )
    assert inverted.status_code == 422

    audience = (
        await client.post(
            base, json={"label": "Adultes", "age_min": 20, "age_max": 40}, headers=alice
        )
    ).json()
    url = f"{base}/{audience['id']}"
    bad_patch = await client.patch(url, json={"age_min": 45}, headers=alice)
    assert bad_patch.status_code == 422
    assert (await client.get(url, headers=alice)).json()["age_min"] == 20  # inchangé


async def test_product_crud(client: AsyncClient, alice: dict, brand_payload: dict):
    brand = await _create_brand(client, alice, brand_payload)
    base = f"{BRANDS}/{brand['id']}/products"

    created = await client.post(
        base,
        json={
            "name": "Café en grains 250 g",
            "description": "Arabica d'altitude.",
            "benefits": ["Torréfaction lente", "Livraison 48 h"],
            "price": "89.90",
        },
        headers=alice,
    )
    assert created.status_code == 201
    product = created.json()
    assert float(product["price"]) == 89.90
    url = f"{base}/{product['id']}"

    patched = await client.patch(url, json={"price": None, "name": "Café moulu"}, headers=alice)
    assert patched.status_code == 200
    assert patched.json()["price"] is None  # le prix est le seul champ effaçable
    assert patched.json()["name"] == "Café moulu"

    negative = await client.patch(url, json={"price": "-1"}, headers=alice)
    assert negative.status_code == 422

    assert (await client.delete(url, headers=alice)).status_code == 204
    assert (await client.get(base, headers=alice)).json() == []


async def test_deleting_a_brand_removes_its_children(
    client: AsyncClient, alice: dict, brand_payload: dict
):
    brand = await _create_brand(client, alice, brand_payload)
    brand_url = f"{BRANDS}/{brand['id']}"
    await client.post(f"{brand_url}/products", json={"name": "Espresso"}, headers=alice)
    await client.post(f"{brand_url}/audiences", json={"label": "Étudiants"}, headers=alice)

    assert (await client.delete(brand_url, headers=alice)).status_code == 204

    stats = (await client.get(f"{BRANDS}/stats", headers=alice)).json()
    assert stats["products"] == 0
    assert stats["audiences"] == 0


# --------------------------------------------------------------------------- #
# Indicateurs de l'accueil
# --------------------------------------------------------------------------- #
async def test_stats_are_scoped_to_the_current_user(
    client: AsyncClient, alice: dict, bob: dict, brand_payload: dict
):
    brand = await _create_brand(client, alice, brand_payload)
    await _create_brand(client, alice, {**brand_payload, "name": "Seconde marque"})
    await client.post(f"{BRANDS}/{brand['id']}/products", json={"name": "Espresso"}, headers=alice)
    await client.post(
        f"{BRANDS}/{brand['id']}/audiences", json={"label": "Étudiants"}, headers=alice
    )

    alice_stats = (await client.get(f"{BRANDS}/stats", headers=alice)).json()
    bob_stats = (await client.get(f"{BRANDS}/stats", headers=bob)).json()

    assert alice_stats == {
        "brands": 2,
        "products": 1,
        "audiences": 1,
        "contents": 0,
        "scheduled_posts": 0,
    }
    assert bob_stats == {
        "brands": 0,
        "products": 0,
        "audiences": 0,
        "contents": 0,
        "scheduled_posts": 0,
    }
