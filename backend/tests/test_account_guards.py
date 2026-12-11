"""Garde-fous contre une facture incontrôlée : vérification d'e-mail, limite
d'inscriptions par adresse IP, plafond de dépense global."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import update

from app.core.planned_models import LlmCall
from app.modules.auth.models import EmailCode
from tests.conftest import API, PASSWORD, auth_headers, create_brand, table_rows


async def _signup(client: AsyncClient, email: str, ip: str | None = None):
    return await client.post(
        f"{API}/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": "Alice Martin"},
        headers={"X-Forwarded-For": ip} if ip else {},
    )


# --------------------------------------------------------------------------- #
# Vérification de l'adresse e-mail
# --------------------------------------------------------------------------- #
async def test_signup_sends_a_code_and_the_account_starts_unverified(
    client: AsyncClient, settings, mailbox, session_factory
):
    settings("email_verification_required", True)
    response = await _signup(client, "alice@example.com")

    assert response.status_code == 201
    assert response.json()["user"]["email_verified"] is False
    assert len(mailbox.sent) == 1
    assert mailbox.sent[0]["to"] == "alice@example.com"
    code = mailbox.last_code()
    # Le code n'est jamais stocké en clair.
    rows = await table_rows(session_factory, "email_codes")
    assert len(rows) == 1 and code not in rows[0]["code_hash"]


async def test_unverified_account_cannot_call_the_ai(
    client: AsyncClient, settings, mailbox, brand_payload, fake_llm
):
    settings("email_verification_required", True)
    headers = auth_headers((await _signup(client, "alice@example.com")).json()["access_token"])
    brand = await create_brand(client, headers, brand_payload)

    blocked = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=headers)
    assert blocked.status_code == 403
    assert "Vérifiez votre adresse e-mail" in blocked.json()["detail"]
    assert fake_llm.calls == []  # aucun appel au modèle

    verified = await client.post(
        f"{API}/auth/verify-email", json={"code": mailbox.last_code()}, headers=headers
    )
    assert verified.status_code == 200
    assert verified.json()["email_verified"] is True

    allowed = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=headers)
    assert allowed.status_code != 403


async def test_wrong_code_is_refused_and_locked_after_too_many_attempts(
    client: AsyncClient, settings, mailbox
):
    settings("email_verification_required", True)
    settings("email_code_max_attempts", 3)
    headers = auth_headers((await _signup(client, "alice@example.com")).json()["access_token"])
    good = mailbox.last_code()
    bad = "000000" if good != "000000" else "111111"

    for _ in range(3):
        response = await client.post(
            f"{API}/auth/verify-email", json={"code": bad}, headers=headers
        )
        assert response.status_code == 400
        assert "incorrect" in response.json()["detail"]

    # Même le bon code est refusé : il faut en demander un nouveau.
    locked = await client.post(f"{API}/auth/verify-email", json={"code": good}, headers=headers)
    assert locked.status_code == 400
    assert "Trop d'essais" in locked.json()["detail"]
    me = await client.get(f"{API}/auth/me", headers=headers)
    assert me.json()["email_verified"] is False


async def test_expired_code_is_refused(client: AsyncClient, settings, mailbox, session_factory):
    settings("email_verification_required", True)
    headers = auth_headers((await _signup(client, "alice@example.com")).json()["access_token"])
    async with session_factory() as session:
        await session.execute(
            update(EmailCode).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await session.commit()

    response = await client.post(
        f"{API}/auth/verify-email", json={"code": mailbox.last_code()}, headers=headers
    )
    assert response.status_code == 400
    assert "expiré" in response.json()["detail"]


async def test_resend_is_rate_limited_then_replaces_the_previous_code(
    client: AsyncClient, settings, mailbox
):
    settings("email_verification_required", True)
    headers = auth_headers((await _signup(client, "alice@example.com")).json()["access_token"])
    first = mailbox.last_code()

    too_soon = await client.post(f"{API}/auth/resend-verification", headers=headers)
    assert too_soon.status_code == 429
    assert len(mailbox.sent) == 1

    settings("email_code_resend_seconds", 0)
    again = await client.post(f"{API}/auth/resend-verification", headers=headers)
    assert again.status_code == 204
    assert len(mailbox.sent) == 2
    second = mailbox.last_code()

    if first != second:
        old = await client.post(f"{API}/auth/verify-email", json={"code": first}, headers=headers)
        assert old.status_code == 400
    new = await client.post(f"{API}/auth/verify-email", json={"code": second}, headers=headers)
    assert new.status_code == 200


async def test_signup_survives_a_mail_outage_and_the_code_can_be_requested_again(
    client: AsyncClient, settings, mailbox
):
    settings("email_verification_required", True)
    mailbox.fail = True
    response = await _signup(client, "alice@example.com")
    assert response.status_code == 201
    headers = auth_headers(response.json()["access_token"])

    failing = await client.post(f"{API}/auth/resend-verification", headers=headers)
    assert failing.status_code == 503

    mailbox.fail = False
    assert (
        await client.post(f"{API}/auth/resend-verification", headers=headers)
    ).status_code == 204
    verified = await client.post(
        f"{API}/auth/verify-email", json={"code": mailbox.last_code()}, headers=headers
    )
    assert verified.status_code == 200


async def test_production_without_smtp_never_logs_the_code(settings, caplog):
    from app.core.mailer import MailerError, UnconfiguredMailer, get_mailer

    settings("environment", "production")
    settings("smtp_host", None)
    mailer = get_mailer()
    assert isinstance(mailer, UnconfiguredMailer)
    try:
        await mailer.send("alice@example.com", "Votre code", "Code : 123456")
    except MailerError:
        pass
    else:
        raise AssertionError("l'envoi aurait dû échouer")
    assert "123456" not in caplog.text


# --------------------------------------------------------------------------- #
# Limite d'inscriptions par adresse IP
# --------------------------------------------------------------------------- #
async def test_signup_limit_per_ip(client: AsyncClient, settings, session_factory):
    settings("signup_limit_per_ip", 2)

    assert (await _signup(client, "a@example.com", "203.0.113.7")).status_code == 201
    assert (await _signup(client, "b@example.com", "203.0.113.7")).status_code == 201
    blocked = await _signup(client, "c@example.com", "203.0.113.7")
    assert blocked.status_code == 429
    assert "Trop de comptes" in blocked.json()["detail"]

    # Une autre adresse n'est pas pénalisée.
    assert (await _signup(client, "d@example.com", "198.51.100.9")).status_code == 201

    users = await table_rows(session_factory, "users")
    assert [user["email"] for user in users] == ["a@example.com", "b@example.com", "d@example.com"]
    assert users[0]["signup_ip"] == "203.0.113.7"


async def test_signup_limit_only_counts_the_last_24_hours(
    client: AsyncClient, settings, session_factory
):
    from app.modules.auth.models import User

    settings("signup_limit_per_ip", 1)
    assert (await _signup(client, "a@example.com", "203.0.113.7")).status_code == 201
    assert (await _signup(client, "b@example.com", "203.0.113.7")).status_code == 429

    async with session_factory() as session:
        await session.execute(
            update(User).values(created_at=datetime.now(UTC) - timedelta(hours=25))
        )
        await session.commit()
    assert (await _signup(client, "b@example.com", "203.0.113.7")).status_code == 201


# --------------------------------------------------------------------------- #
# Plafond de dépense global quotidien
# --------------------------------------------------------------------------- #
async def _spend(session_factory, amount: str, hours_ago: int = 0) -> None:
    async with session_factory() as session:
        session.add(
            LlmCall(
                task="generate_post",
                provider="gemini",
                model="gemini-4-hydrogen",
                cost=Decimal(amount),
                created_at=datetime.now(UTC) - timedelta(hours=hours_ago),
            )
        )
        await session.commit()


async def test_global_daily_budget_blocks_every_user(
    client: AsyncClient, settings, session_factory, alice, bob, brand_payload, fake_llm
):
    settings("ai_daily_budget_usd", 1.0)
    brand = await create_brand(client, bob, brand_payload)
    # La dépense vient d'un autre compte (ici : aucun utilisateur rattaché).
    await _spend(session_factory, "0.60")
    await _spend(session_factory, "0.40")

    blocked = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=bob)
    assert blocked.status_code == 429
    assert "plafond" in blocked.json()["detail"]
    assert fake_llm.calls == []


async def test_global_daily_budget_ignores_older_spend_and_can_be_disabled(
    client: AsyncClient, settings, session_factory, alice, brand_payload
):
    brand = await create_brand(client, alice, brand_payload)
    settings("ai_daily_budget_usd", 1.0)
    await _spend(session_factory, "5.00", hours_ago=25)
    await _spend(session_factory, "0.99")
    assert (
        await client.post(f"{API}/brands/{brand['id']}/analyze", headers=alice)
    ).status_code != 429

    await _spend(session_factory, "0.50")
    assert (
        await client.post(f"{API}/brands/{brand['id']}/analyze", headers=alice)
    ).status_code == 429

    settings("ai_daily_budget_usd", 0)
    assert (
        await client.post(f"{API}/brands/{brand['id']}/analyze", headers=alice)
    ).status_code != 429
