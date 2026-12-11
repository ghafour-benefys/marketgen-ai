"""Limite de tentatives sur la connexion, et fermeture de la documentation de l'API."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import update

from app.modules.auth.models import LoginAttempt
from tests.conftest import API, PASSWORD, register, table_rows


async def _login(client: AsyncClient, email: str, password: str, ip: str = "203.0.113.7"):
    return await client.post(
        f"{API}/auth/login",
        json={"email": email, "password": password},
        headers={"X-Forwarded-For": ip},
    )


async def test_login_is_locked_after_too_many_failures(client: AsyncClient, settings):
    settings("login_max_attempts", 3)
    await register(client, "alice@example.com")

    for _ in range(3):
        assert (
            await _login(client, "alice@example.com", "mauvais-mot-de-passe")
        ).status_code == 401

    # Même le bon mot de passe est refusé pendant le blocage.
    locked = await _login(client, "alice@example.com", PASSWORD)
    assert locked.status_code == 429
    assert "Trop de tentatives" in locked.json()["detail"]
    assert locked.headers["retry-after"] == str(15 * 60)

    # Le blocage vise le couple (e-mail, IP) : le vrai titulaire, ailleurs, se connecte.
    assert (
        await _login(client, "alice@example.com", PASSWORD, ip="198.51.100.9")
    ).status_code == 200


async def test_login_lock_expires_after_the_window(client: AsyncClient, settings, session_factory):
    settings("login_max_attempts", 2)
    await register(client, "alice@example.com")
    for _ in range(2):
        await _login(client, "alice@example.com", "mauvais-mot-de-passe")
    assert (await _login(client, "alice@example.com", PASSWORD)).status_code == 429

    async with session_factory() as session:
        await session.execute(
            update(LoginAttempt).values(created_at=datetime.now(UTC) - timedelta(minutes=16))
        )
        await session.commit()
    assert (await _login(client, "alice@example.com", PASSWORD)).status_code == 200


async def test_successful_login_resets_the_counter(client: AsyncClient, settings, session_factory):
    settings("login_max_attempts", 3)
    await register(client, "alice@example.com")
    for _ in range(2):
        await _login(client, "alice@example.com", "mauvais-mot-de-passe")
    assert (await _login(client, "alice@example.com", PASSWORD)).status_code == 200
    assert await table_rows(session_factory, "login_attempts") == []

    for _ in range(2):
        assert (
            await _login(client, "alice@example.com", "mauvais-mot-de-passe")
        ).status_code == 401
    assert (await _login(client, "alice@example.com", PASSWORD)).status_code == 200


async def test_one_ip_cannot_try_many_accounts(client: AsyncClient, settings):
    settings("login_max_attempts_per_ip", 4)
    for index in range(4):
        response = await _login(client, f"inconnu{index}@example.com", "mot-de-passe-devine")
        assert response.status_code == 401
    blocked = await _login(client, "encore-un@example.com", "mot-de-passe-devine")
    assert blocked.status_code == 429


async def test_one_account_attacked_from_many_ips_is_locked(client: AsyncClient, settings):
    settings("login_max_attempts", 2)  # plafond toutes adresses confondues : 2 x 4 = 8
    await register(client, "alice@example.com")
    for index in range(8):
        response = await _login(client, "alice@example.com", "devine", ip=f"203.0.113.{index}")
        assert response.status_code == 401
    assert (
        await _login(client, "alice@example.com", "devine", ip="203.0.113.99")
    ).status_code == 429


async def test_unknown_email_and_wrong_password_give_the_same_answer(client: AsyncClient):
    await register(client, "alice@example.com")
    wrong = await _login(client, "alice@example.com", "mauvais-mot-de-passe")
    unknown = await _login(client, "personne@example.com", "mauvais-mot-de-passe")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_api_documentation_is_closed_by_default(client: AsyncClient):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert (await client.get(path)).status_code == 404
    assert (await client.get("/health")).status_code == 200


def test_api_documentation_can_be_enabled_for_development(settings):
    from app.main import create_app

    settings("enable_docs", True)
    paths = {getattr(route, "path", None) for route in create_app().routes}
    assert {"/docs", "/openapi.json"} <= paths
