from datetime import timedelta

from httpx import AsyncClient

from app.core.security import create_token
from tests.conftest import API, PASSWORD, auth_headers, register


async def test_register_returns_user_and_tokens(client: AsyncClient):
    data = await register(client, "Alice@Example.com", "Alice Martin")

    assert data["user"]["email"] == "alice@example.com"  # email normalisé
    assert data["user"]["full_name"] == "Alice Martin"
    assert data["user"]["role"] == "user"
    assert "password_hash" not in data["user"]
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 15 * 60
    assert data["access_token"] and data["refresh_token"]


async def test_register_rejects_duplicate_email(client: AsyncClient):
    await register(client, "alice@example.com")
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "ALICE@example.com", "password": PASSWORD, "full_name": "Autre Alice"},
    )
    assert response.status_code == 409


async def test_register_rejects_short_password_and_bad_email(client: AsyncClient):
    short = await client.post(
        f"{API}/auth/register",
        json={"email": "alice@example.com", "password": "court", "full_name": "Alice"},
    )
    assert short.status_code == 422

    bad_email = await client.post(
        f"{API}/auth/register",
        json={"email": "pas-un-email", "password": PASSWORD, "full_name": "Alice"},
    )
    assert bad_email.status_code == 422


async def test_login_success(client: AsyncClient):
    await register(client, "alice@example.com")
    response = await client.post(
        f"{API}/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "alice@example.com"

    me = await client.get(f"{API}/auth/me", headers=auth_headers(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


async def test_login_wrong_password_or_unknown_user(client: AsyncClient):
    await register(client, "alice@example.com")
    wrong = await client.post(
        f"{API}/auth/login", json={"email": "alice@example.com", "password": "mauvais-mdp"}
    )
    unknown = await client.post(
        f"{API}/auth/login", json={"email": "inconnu@example.com", "password": PASSWORD}
    )
    assert wrong.status_code == 401
    assert unknown.status_code == 401
    # Même message dans les deux cas : on ne révèle pas quels comptes existent.
    assert wrong.json()["detail"] == unknown.json()["detail"]


async def test_me_requires_a_token(client: AsyncClient):
    assert (await client.get(f"{API}/auth/me")).status_code == 401
    garbage = await client.get(f"{API}/auth/me", headers=auth_headers("n.importe.quoi"))
    assert garbage.status_code == 401


async def test_expired_access_token_is_rejected(client: AsyncClient):
    data = await register(client, "alice@example.com")
    expired = create_token(data["user"]["id"], "access", timedelta(seconds=-1))

    response = await client.get(f"{API}/auth/me", headers=auth_headers(expired))

    assert response.status_code == 401
    assert response.json()["detail"] == "Jeton expiré."


async def test_refresh_issues_a_new_working_access_token(client: AsyncClient):
    data = await register(client, "alice@example.com")

    response = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": data["refresh_token"]}
    )

    assert response.status_code == 200
    new_access = response.json()["access_token"]
    assert new_access != data["access_token"]
    me = await client.get(f"{API}/auth/me", headers=auth_headers(new_access))
    assert me.status_code == 200


async def test_refresh_rejects_access_and_expired_tokens(client: AsyncClient):
    data = await register(client, "alice@example.com")

    with_access = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": data["access_token"]}
    )
    assert with_access.status_code == 401

    expired = create_token(data["user"]["id"], "refresh", timedelta(seconds=-1))
    with_expired = await client.post(f"{API}/auth/refresh", json={"refresh_token": expired})
    assert with_expired.status_code == 401


async def test_refresh_token_cannot_be_used_as_access_token(client: AsyncClient):
    data = await register(client, "alice@example.com")
    response = await client.get(f"{API}/auth/me", headers=auth_headers(data["refresh_token"]))
    assert response.status_code == 401
