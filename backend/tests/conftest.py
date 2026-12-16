"""Fixtures de test.

Les tests s'exécutent contre une vraie base PostgreSQL (types ARRAY / JSONB / ENUM),
dans une base dédiée `<nom>_test` créée automatiquement à côté de celle de
DATABASE_URL. Définissez TEST_DATABASE_URL pour en imposer une autre.
"""

import os
import secrets
from collections.abc import AsyncIterator

# Doit précéder tout import de `app` : la configuration lit l'environnement.
os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))
# Aucun test n'appelle Gemini : la clé est vidée et le fournisseur est remplacé.
os.environ["GEMINI_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["OPENROUTER_API_KEY"] = ""
# Garde-fous de compte : désactivés par défaut, activés dans les tests qui les vérifient
# (tous les tests partagent la même adresse IP et créent leurs comptes sans e-mail).
os.environ["EMAIL_VERIFICATION_REQUIRED"] = "false"
os.environ["SIGNUP_LIMIT_PER_IP"] = "0"
os.environ["ENVIRONMENT"] = "test"
os.environ["SMTP_HOST"] = ""
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/marketgen"
)

import asyncpg  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import URL, make_url  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool  # noqa: E402

import app.core.planned_models  # noqa: E402, F401
import app.modules.content.models  # noqa: E402, F401
from app.ai.images import get_image_provider
from app.ai.providers import get_llm_provider  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_db, get_session_factory  # noqa: E402
from app.core.mailer import get_mailer  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.social.service import get_instagram_client, get_meta_client
from tests.fakes import FakeProvider  # noqa: E402


def _test_database_url() -> URL:
    explicit = os.getenv("TEST_DATABASE_URL")
    if explicit:
        return make_url(explicit)
    url = make_url(get_settings().database_url)
    return url.set(database=f"{url.database}_test")


async def _ensure_database(url: URL) -> None:
    connection = await asyncpg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        database="postgres",
    )
    try:
        exists = await connection.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", url.database
        )
        if not exists:
            await connection.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await connection.close()


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    url = _test_database_url()
    await _ensure_database(url)
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
        await connection.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def fake_llm() -> FakeProvider:
    """Fournisseur factice de l'API testée : scriptable (`queue`) et inspectable (`calls`)."""
    return FakeProvider()


class Mailbox:
    """Boîte d'envoi factice : les e-mails sont gardés en mémoire."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []
        self.fail = False

    async def send(self, to: str, subject: str, body: str) -> None:
        if self.fail:
            from app.core.mailer import MailerError

            raise MailerError("Envoi impossible.")
        self.sent.append({"to": to, "subject": subject, "body": body})

    def last_code(self) -> str:
        import re

        return re.search(r"\b(\d{6})\b", self.sent[-1]["body"]).group(1)


@pytest.fixture
def mailbox() -> Mailbox:
    return Mailbox()


@pytest.fixture
def settings(monkeypatch):
    """Réglages modifiables le temps d'un test : `settings("signup_limit_per_ip", 2)`."""
    current = get_settings()

    def change(name: str, value) -> None:
        monkeypatch.setattr(current, name, value)

    return change


@pytest_asyncio.fixture
async def session_factory(engine: AsyncEngine) -> async_sessionmaker:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def client(
    engine: AsyncEngine,
    session_factory: async_sessionmaker,
    fake_llm: FakeProvider,
    mailbox: Mailbox,
) -> AsyncIterator[AsyncClient]:
    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_llm_provider] = lambda: fake_llm
    app.dependency_overrides[get_mailer] = lambda: mailbox
    # Aucun service d'image par défaut : les tests qui en veulent un le remplacent.
    app.dependency_overrides[get_image_provider] = lambda: None
    # Aucune application Meta par défaut : les tests de publication en fournissent une.
    app.dependency_overrides[get_meta_client] = lambda: None
    app.dependency_overrides[get_instagram_client] = lambda: None
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()

    # Toutes les tables dépendent de `users` : un seul TRUNCATE remet la base à zéro.
    async with engine.begin() as connection:
        tables = "users, login_attempts, revoked_sessions"
        await connection.execute(text(f"TRUNCATE TABLE {tables} CASCADE"))


# --------------------------------------------------------------------------- #
# Aides
# --------------------------------------------------------------------------- #
API = "/api/v1"
PASSWORD = "MotDePasse!123"


async def register(client: AsyncClient, email: str, full_name: str = "Alice Martin") -> dict:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": full_name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def brand_payload() -> dict:
    return {
        "name": "Atlas Café",
        "sector": "Alimentation & Restauration",
        "description": "Torréfacteur artisanal à Casablanca.",
        "tone": "emotionnel",
        "languages": ["fr", "darija"],
        "objectives": ["notoriete", "engagement"],
        "brand_guidelines": {
            "colors": {"primary": "#6366F1", "secondary": "#8B5CF6", "accent": "#EC4899"},
            "words_to_use": ["artisanal", "local"],
            "words_to_avoid": ["industriel"],
        },
    }


@pytest_asyncio.fixture
async def alice(client: AsyncClient) -> dict[str, str]:
    data = await register(client, "alice@example.com", "Alice Martin")
    return auth_headers(data["access_token"])


@pytest_asyncio.fixture
async def bob(client: AsyncClient) -> dict[str, str]:
    data = await register(client, "bob@example.com", "Bob Durand")
    return auth_headers(data["access_token"])


async def create_brand(client: AsyncClient, headers: dict, payload: dict) -> dict:
    response = await client.post(f"{API}/brands", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def table_rows(session_factory: async_sessionmaker, table: str) -> list[dict]:
    """Lignes d'une table, pour vérifier ce qui a réellement été écrit en base."""
    async with session_factory() as session:
        result = await session.execute(text(f"SELECT * FROM {table} ORDER BY created_at"))
        return [dict(row) for row in result.mappings()]
