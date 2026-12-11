"""GeminiProvider : requête envoyée, compteurs de jetons, traduction des erreurs.

Le client du SDK est remplacé par un double local : aucun appel réseau.
"""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.ai.errors import (
    AIConfigurationError,
    AIEmptyResponseError,
    AIQuotaError,
    LLMProviderError,
)
from app.ai.providers import GeminiProvider, LLMResult, ProviderChain, get_llm_provider
from app.core.config import get_settings
from tests.conftest import API, create_brand, register

MESSAGES = [
    {"role": "system", "content": "Tu es un rédacteur."},
    {"role": "user", "content": "Écris un post."},
]
SCHEMA = {"type": "object", "properties": {"answer": {"type": "integer"}}}


class _StatusError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


def _interaction(**overrides):
    values = {
        "output_text": '{"answer": 42}',
        "status": "completed",
        "errors": None,
        "model": "gemini-4-hydrogen",
        "usage": SimpleNamespace(
            total_input_tokens=120,
            total_output_tokens=30,
            total_thought_tokens=50,
            total_tokens=200,
        ),
    }
    return SimpleNamespace(**{**values, **overrides})


def _provider(outcome) -> GeminiProvider:
    """Fournisseur dont le client renvoie `outcome` (ou le lève si c'est une exception)."""
    provider = GeminiProvider(api_key="cle-de-test", model="gemini-4-hydrogen")
    requests: list[dict] = []

    async def create(**request):
        requests.append(request)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    provider._client = SimpleNamespace(
        aio=SimpleNamespace(interactions=SimpleNamespace(create=create))
    )
    provider.requests = requests
    return provider


async def test_request_asks_for_json_and_counts_real_tokens():
    provider = _provider(_interaction())

    result = await provider.complete(MESSAGES, 0.8, 16000, SCHEMA)

    request = provider.requests[0]
    assert request["model"] == "gemini-4-hydrogen"
    assert request["system_instruction"] == "Tu es un rédacteur."
    assert request["input"] == "Écris un post."
    assert request["store"] is False
    assert request["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": SCHEMA,
    }
    assert request["generation_config"]["max_output_tokens"] == 16000
    assert "temperature" not in request["generation_config"]
    assert result.text == '{"answer": 42}'
    assert result.prompt_tokens == 120
    assert result.completion_tokens == 80  # réponse (30) + réflexion (50)
    assert result.model == "gemini-4-hydrogen"


async def test_repair_conversation_is_sent_as_one_labelled_text():
    provider = _provider(_interaction())
    conversation = [
        *MESSAGES,
        {"role": "assistant", "content": "pas du JSON"},
        {"role": "user", "content": "Corrige."},
    ]

    await provider.complete(conversation, 0.0, 16000)

    sent = provider.requests[0]["input"]
    assert sent.index("Écris un post.") < sent.index("pas du JSON") < sent.index("Corrige.")
    assert "response_format" not in provider.requests[0]


@pytest.mark.parametrize(
    ("error", "expected", "status", "fragment"),
    [
        (_StatusError(401), AIConfigurationError, 503, "GEMINI_API_KEY"),
        (_StatusError(403), AIConfigurationError, 503, "GEMINI_API_KEY"),
        (_StatusError(404), AIConfigurationError, 503, "GEMINI_MODEL"),
        (_StatusError(429), AIQuotaError, 429, "quota"),
        (_StatusError(503), LLMProviderError, 503, "indisponible"),
        (_StatusError(504), LLMProviderError, 504, "temps"),
        (httpx.ReadTimeout("trop long"), LLMProviderError, 504, "temps"),
        (httpx.ConnectError("réseau coupé"), LLMProviderError, 503, "joindre"),
    ],
)
async def test_sdk_errors_become_clear_messages(error, expected, status, fragment):
    with pytest.raises(expected) as raised:
        await _provider(error).complete(MESSAGES, 0.3, 1000)

    assert raised.value.status_code == status
    assert fragment in raised.value.message


async def test_empty_response_is_reported():
    with pytest.raises(AIEmptyResponseError) as raised:
        await _provider(_interaction(output_text="  ")).complete(MESSAGES, 0.3, 1000)

    assert "vide" in raised.value.message


async def test_blocked_generation_is_reported():
    blocked = _interaction(output_text=None, errors=[SimpleNamespace(code="safety", message="")])

    with pytest.raises(LLMProviderError) as raised:
        await _provider(blocked).complete(MESSAGES, 0.3, 1000)

    assert "bloqué" in raised.value.message


# --------------------------------------------------------------------------- #
# Chaîne de secours
# --------------------------------------------------------------------------- #
class _Scripted:
    """Fournisseur minimal : lève l'erreur donnée, ou répond."""

    def __init__(self, name: str, model: str, error: Exception | None = None, delay: float = 0):
        self.name, self.model, self.error, self.delay, self.calls = name, model, error, delay, 0

    async def complete(self, messages, temperature, max_tokens, json_schema=None):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return LLMResult(text="{}", prompt_tokens=1, completion_tokens=1, model=self.model,
                         provider=self.name)  # fmt: skip


@pytest.mark.parametrize(
    "error",
    [
        LLMProviderError("saturé", status_code=503),
        AIQuotaError("quota"),
        LLMProviderError("trop lent", status_code=504),
    ],
)
async def test_chain_falls_back_on_overload_quota_and_timeout(error):
    primary = _Scripted("gemini", "gemini-4-hydrogen", error)
    backup = _Scripted("gemini", "gemini-3.8-flash")
    chain = ProviderChain([primary, backup])

    result = await chain.complete(MESSAGES, 0.3, 1000)

    assert (result.provider, result.model) == ("gemini", "gemini-3.8-flash")
    assert (primary.calls, backup.calls) == (1, 1)
    # Le fournisseur en panne est mis de côté : l'appel suivant ne l'attend pas.
    await chain.complete(MESSAGES, 0.3, 1000)
    assert (primary.calls, backup.calls) == (1, 2)


async def test_chain_falls_back_when_a_provider_hangs():
    slow = _Scripted("gemini", "gemini-4-hydrogen", delay=5)
    backup = _Scripted("gemini", "gemini-3.8-flash")
    chain = ProviderChain([slow, backup], attempt_timeout=0.05, grace=0)

    result = await chain.complete(MESSAGES, 0.3, 1000)

    assert result.model == "gemini-3.8-flash"


async def test_chain_does_not_hide_a_refused_key():
    primary = _Scripted("gemini", "gemini-4-hydrogen", AIConfigurationError("clé refusée"))
    backup = _Scripted("gemini", "gemini-3.8-flash")

    with pytest.raises(AIConfigurationError):
        await ProviderChain([primary, backup]).complete(MESSAGES, 0.3, 1000)
    assert backup.calls == 0


async def test_chain_reports_the_last_error_when_everything_is_down():
    providers = [
        _Scripted("gemini", "a", LLMProviderError("saturé", status_code=503)),
        _Scripted("gemini", "b", AIQuotaError("quota dépassé")),
    ]
    chain = ProviderChain(providers)

    with pytest.raises(AIQuotaError):
        await chain.complete(MESSAGES, 0.3, 1000)
    # Tous de côté : ils sont quand même réessayés à la demande suivante.
    with pytest.raises(AIQuotaError):
        await chain.complete(MESSAGES, 0.3, 1000)
    assert [p.calls for p in providers] == [2, 2]


def test_configuration_builds_the_gemini_chain(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "cle-de-test")
    monkeypatch.setattr(settings, "gemini_model", "gemini-4-hydrogen")
    monkeypatch.setattr(settings, "gemini_fallback_model", "gemini-3.8-flash")
    get_llm_provider.cache_clear()
    try:
        chain = get_llm_provider()
        assert chain.describe()[:2] == ["gemini:gemini-4-hydrogen", "gemini:gemini-3.8-flash"]
    finally:
        get_llm_provider.cache_clear()


# --------------------------------------------------------------------------- #
# Limite d'usage par utilisateur
# --------------------------------------------------------------------------- #
async def test_ai_routes_refuse_a_user_over_the_daily_limit(
    client: AsyncClient, brand_payload: dict, fake_llm, session_factory, monkeypatch
):
    alice = await register(client, "alice@example.com")
    bob = await register(client, "bob@example.com", "Bob Durand")
    headers = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}
    brand = await create_brand(client, headers, brand_payload)
    bob_brand = await create_brand(client, bob_headers, brand_payload)
    monkeypatch.setattr(get_settings(), "ai_daily_call_limit", 2)

    for _ in range(2):  # un appel au modèle par analyse
        response = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=headers)
        assert response.status_code == 200, response.text
    calls_before = len(fake_llm.calls)

    refused = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=headers)

    assert refused.status_code == 429
    assert "limite de 2 appels" in refused.json()["detail"]
    assert len(fake_llm.calls) == calls_before  # aucun appel au modèle une fois la limite atteinte
    # La limite est propre à chaque utilisateur.
    other = await client.post(f"{API}/brands/{bob_brand['id']}/analyze", headers=bob_headers)
    assert other.status_code == 200, other.text

    # Les appels de plus de 24 heures ne comptent plus.
    async with session_factory() as session:
        await session.execute(text("UPDATE llm_calls SET created_at = now() - interval '25 hours'"))
        await session.commit()
    again = await client.post(f"{API}/brands/{brand['id']}/analyze", headers=headers)
    assert again.status_code == 200, again.text
