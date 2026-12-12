"""Déconnexion révoquée côté serveur et suppression de compte."""

from httpx import AsyncClient
from sqlalchemy import text

from tests.conftest import API, PASSWORD, auth_headers, create_brand, register
from tests.fakes import FakeProvider
from tests.test_generation import _batch


async def _count(session_factory, table: str) -> int:
    async with session_factory() as session:
        return (await session.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()


async def _login(client: AsyncClient, email: str) -> dict:
    response = await client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# Déconnexion
# --------------------------------------------------------------------------- #
async def test_logout_revokes_the_access_and_refresh_tokens(client: AsyncClient):
    session = await register(client, "alice@example.com")
    headers = auth_headers(session["access_token"])
    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 200

    out = await client.post(
        f"{API}/auth/logout", json={"refresh_token": session["refresh_token"]}
    )
    assert out.status_code == 204

    # Le jeton d'accès volé ou gardé en mémoire ne sert plus, le rafraîchissement non plus.
    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 401
    refused = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": session["refresh_token"]}
    )
    assert refused.status_code == 401


async def test_logout_closes_the_tokens_obtained_by_refresh(client: AsyncClient):
    """Un onglet rouvert par F5 a d'autres jetons, de la même session : ils tombent aussi."""
    first = await register(client, "alice@example.com")
    renewed = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    second = renewed.json()
    assert second["access_token"] != first["access_token"]

    await client.post(f"{API}/auth/logout", json={"refresh_token": second["refresh_token"]})

    for tokens in (first, second):
        me = await client.get(f"{API}/auth/me", headers=auth_headers(tokens["access_token"]))
        assert me.status_code == 401
        again = await client.post(
            f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert again.status_code == 401


async def test_logout_leaves_other_sessions_open(client: AsyncClient):
    """Se déconnecter sur un appareil ne ferme pas la session ouverte sur un autre."""
    phone = await register(client, "alice@example.com")
    laptop = await _login(client, "alice@example.com")

    await client.post(f"{API}/auth/logout", json={"refresh_token": phone["refresh_token"]})

    assert (
        await client.get(f"{API}/auth/me", headers=auth_headers(laptop["access_token"]))
    ).status_code == 200
    # Et l'on peut se reconnecter normalement après une déconnexion.
    again = await _login(client, "alice@example.com")
    assert (
        await client.get(f"{API}/auth/me", headers=auth_headers(again["access_token"]))
    ).status_code == 200


async def test_logout_with_a_bad_token_is_harmless(client: AsyncClient, session_factory):
    assert (
        await client.post(f"{API}/auth/logout", json={"refresh_token": "n'importe quoi"})
    ).status_code == 204
    session = await register(client, "alice@example.com")
    # Un jeton d'accès n'est pas un jeton de rafraîchissement : rien n'est révoqué.
    await client.post(f"{API}/auth/logout", json={"refresh_token": session["access_token"]})
    assert await _count(session_factory, "revoked_sessions") == 0
    for _ in range(2):  # deux déconnexions de suite : une seule ligne
        await client.post(f"{API}/auth/logout", json={"refresh_token": session["refresh_token"]})
    assert await _count(session_factory, "revoked_sessions") == 1


# --------------------------------------------------------------------------- #
# Suppression de compte
# --------------------------------------------------------------------------- #
async def test_delete_account_requires_the_password(client: AsyncClient, alice: dict):
    wrong = await client.post(
        f"{API}/auth/delete-account", json={"password": "pas-le-bon"}, headers=alice
    )
    assert wrong.status_code == 403
    assert wrong.json()["detail"] == "Mot de passe incorrect."
    assert (await client.get(f"{API}/auth/me", headers=alice)).status_code == 200

    anonymous = await client.post(f"{API}/auth/delete-account", json={"password": PASSWORD})
    assert anonymous.status_code == 401


async def test_delete_account_removes_the_user_and_all_their_data(
    client: AsyncClient,
    alice: dict,
    bob: dict,
    brand_payload: dict,
    fake_llm: FakeProvider,
    session_factory,
):
    brand = await create_brand(client, alice, brand_payload)
    base = f"{API}/brands/{brand['id']}"
    await client.post(f"{base}/products", json={"name": "Café moulu"}, headers=alice)
    brief = await client.post(
        f"{base}/briefs",
        json={"objective": "conversion", "platforms": ["instagram"], "language": "fr"},
        headers=alice,
    )
    fake_llm.queue(_batch("instagram"))
    generated = await client.post(f"{API}/briefs/{brief.json()['id']}/generate", headers=alice)
    assert generated.status_code == 201, generated.text
    bob_brand = await create_brand(client, bob, {**brand_payload, "name": "Marque de Bob"})
    await client.post(
        f"{API}/auth/login", json={"email": "alice@example.com", "password": "mauvais"}
    )

    deleted = await client.post(
        f"{API}/auth/delete-account", json={"password": PASSWORD}, headers=alice
    )
    assert deleted.status_code == 204

    # Le compte n'existe plus : jeton refusé, connexion impossible, adresse de nouveau libre.
    assert (await client.get(f"{API}/auth/me", headers=alice)).status_code == 401
    # Ses données sont parties avec lui ; celles de Bob sont intactes.
    assert await _count(session_factory, "users") == 1
    assert await _count(session_factory, "brands") == 1
    assert await _count(session_factory, "products") == 0
    assert await _count(session_factory, "audiences") == 0
    assert await _count(session_factory, "briefs") == 0
    assert await _count(session_factory, "contents") == 0
    assert await _count(session_factory, "content_versions") == 0
    assert await _count(session_factory, "email_codes") == 0
    assert await _count(session_factory, "login_attempts") == 0
    assert (await client.get(f"{API}/brands/{bob_brand['id']}", headers=bob)).status_code == 200
    login = await client.post(
        f"{API}/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert login.status_code == 401
    await register(client, "alice@example.com")
