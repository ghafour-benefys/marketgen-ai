"""Parcours « mot de passe oublié »."""

from httpx import AsyncClient

from tests.conftest import API, PASSWORD, auth_headers, register

NEW_PASSWORD = "NouveauSecret!456"


async def _forgot(client: AsyncClient, email: str):
    return await client.post(f"{API}/auth/forgot-password", json={"email": email})


async def _reset(client: AsyncClient, email: str, code: str, password: str = NEW_PASSWORD):
    return await client.post(
        f"{API}/auth/reset-password",
        json={"email": email, "code": code, "new_password": password},
    )


async def _login(client: AsyncClient, email: str, password: str):
    return await client.post(f"{API}/auth/login", json={"email": email, "password": password})


async def test_full_reset_flow(client: AsyncClient, mailbox):
    await register(client, "alice@example.com")

    assert (await _forgot(client, "Alice@Example.com")).status_code == 204
    assert mailbox.sent[-1]["to"] == "alice@example.com"
    assert "mot de passe" in mailbox.sent[-1]["subject"]

    assert (await _reset(client, "alice@example.com", mailbox.last_code())).status_code == 204
    assert (await _login(client, "alice@example.com", PASSWORD)).status_code == 401
    assert (await _login(client, "alice@example.com", NEW_PASSWORD)).status_code == 200


async def test_forgot_password_does_not_reveal_whether_an_account_exists(
    client: AsyncClient, mailbox
):
    await register(client, "alice@example.com")
    known = await _forgot(client, "alice@example.com")
    unknown = await _forgot(client, "personne@example.com")

    assert known.status_code == unknown.status_code == 204
    assert known.content == unknown.content == b""
    assert [mail["to"] for mail in mailbox.sent] == ["alice@example.com"]

    # Même réponse au moment de saisir le code.
    wrong = await _reset(client, "alice@example.com", "000000")
    nobody = await _reset(client, "personne@example.com", "000000")
    assert wrong.status_code == nobody.status_code == 400
    assert wrong.json() == nobody.json()


async def test_reset_code_cannot_be_reused_and_a_weak_password_is_refused(
    client: AsyncClient, mailbox
):
    await register(client, "alice@example.com")
    await _forgot(client, "alice@example.com")
    code = mailbox.last_code()

    assert (await _reset(client, "alice@example.com", code, "court")).status_code == 422
    assert (await _reset(client, "alice@example.com", code)).status_code == 204
    assert (await _reset(client, "alice@example.com", code, "AutreSecret!789")).status_code == 400
    assert (await _login(client, "alice@example.com", NEW_PASSWORD)).status_code == 200


async def test_reset_code_is_locked_after_too_many_wrong_attempts(
    client: AsyncClient, settings, mailbox
):
    settings("email_code_max_attempts", 3)
    await register(client, "alice@example.com")
    await _forgot(client, "alice@example.com")
    good = mailbox.last_code()
    bad = "000000" if good != "000000" else "111111"

    for _ in range(3):
        assert (await _reset(client, "alice@example.com", bad)).status_code == 400
    assert (await _reset(client, "alice@example.com", good)).status_code == 400
    assert (await _login(client, "alice@example.com", PASSWORD)).status_code == 200


async def test_reset_closes_the_sessions_opened_before(client: AsyncClient, mailbox):
    import asyncio

    data = await register(client, "alice@example.com")
    old_access, old_refresh = data["access_token"], data["refresh_token"]
    assert (await client.get(f"{API}/auth/me", headers=auth_headers(old_access))).status_code == 200

    await asyncio.sleep(1.1)  # les jetons sont datés à la seconde
    await _forgot(client, "alice@example.com")
    assert (await _reset(client, "alice@example.com", mailbox.last_code())).status_code == 204

    assert (await client.get(f"{API}/auth/me", headers=auth_headers(old_access))).status_code == 401
    refused = await client.post(f"{API}/auth/refresh", json={"refresh_token": old_refresh})
    assert refused.status_code == 401

    fresh = (await _login(client, "alice@example.com", NEW_PASSWORD)).json()
    me = await client.get(f"{API}/auth/me", headers=auth_headers(fresh["access_token"]))
    assert me.status_code == 200


async def test_reset_also_verifies_the_email_and_lifts_the_login_lock(
    client: AsyncClient, settings, mailbox
):
    settings("email_verification_required", True)
    settings("email_code_resend_seconds", 0)
    settings("login_max_attempts", 2)
    await register(client, "alice@example.com")
    for _ in range(2):
        await _login(client, "alice@example.com", "mauvais-mot-de-passe")
    assert (await _login(client, "alice@example.com", PASSWORD)).status_code == 429

    await _forgot(client, "alice@example.com")
    assert (await _reset(client, "alice@example.com", mailbox.last_code())).status_code == 204
    logged = await _login(client, "alice@example.com", NEW_PASSWORD)
    assert logged.status_code == 200
    assert logged.json()["user"]["email_verified"] is True


async def test_codes_per_day_are_capped(client: AsyncClient, settings, mailbox):
    settings("email_code_resend_seconds", 0)
    settings("email_code_daily_limit", 3)
    await register(client, "alice@example.com")
    for _ in range(5):
        assert (await _forgot(client, "alice@example.com")).status_code == 204
    assert len(mailbox.sent) == 3


async def test_forgot_password_stays_silent_when_mail_fails(client: AsyncClient, mailbox):
    await register(client, "alice@example.com")
    mailbox.fail = True
    assert (await _forgot(client, "alice@example.com")).status_code == 204
