"""GenericOpenAIProvider (Groq, OpenRouter) : requête, réponse, erreurs, configuration.

Le transport HTTP est remplacé par un double local : aucun appel réseau.
"""

import json

import httpx
import pytest

from app.ai.errors import AIConfigurationError, AIEmptyResponseError, AIQuotaError, LLMProviderError
from app.ai.providers import GenericOpenAIProvider, ProviderChain, build_providers
from app.core.config import get_settings

MESSAGES = [
    {"role": "system", "content": "Tu réponds en JSON."},
    {"role": "user", "content": "Écris un post."},
]
SCHEMA = {"type": "object", "properties": {"answer": {"type": "integer"}}}
ANSWER = {
    "model": "openai/gpt-oss-120b",
    "choices": [{"message": {"role": "assistant", "content": '{"answer": 42}'}}],
    "usage": {"prompt_tokens": 120, "completion_tokens": 30},
}


def _provider(handler, **options) -> GenericOpenAIProvider:
    return GenericOpenAIProvider(
        name="groq",
        label="Groq",
        base_url="https://api.groq.test/openai/v1",
        api_key="cle-de-test",
        model="openai/gpt-oss-120b",
        key_var="GROQ_API_KEY",
        model_var="GROQ_MODEL",
        transport=httpx.MockTransport(handler),
        **options,
    )


async def test_request_follows_the_openai_format_and_returns_real_usage():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["auth"] = str(request.url), request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=ANSWER)

    result = await _provider(handler, reasoning_effort="low").complete(MESSAGES, 0.8, 16000, SCHEMA)

    assert seen["url"] == "https://api.groq.test/openai/v1/chat/completions"
    assert seen["auth"] == "Bearer cle-de-test"
    assert seen["body"]["model"] == "openai/gpt-oss-120b"
    assert seen["body"]["messages"] == MESSAGES
    assert seen["body"]["max_tokens"] == 4000  # plafonné pour l'offre gratuite
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["reasoning_effort"] == "low"
    assert (result.provider, result.model) == ("groq", "openai/gpt-oss-120b")
    assert (result.text, result.prompt_tokens, result.completion_tokens) == (
        '{"answer": 42}',
        120,
        30,
    )


async def test_json_schema_mode_sends_the_schema():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=ANSWER)

    await _provider(handler, json_mode="json_schema").complete(MESSAGES, 0.3, 1000, SCHEMA)

    assert seen["body"]["response_format"]["type"] == "json_schema"
    assert seen["body"]["response_format"]["json_schema"]["schema"] == SCHEMA


@pytest.mark.parametrize(
    ("status", "expected", "code", "fragment"),
    [
        (401, AIConfigurationError, 503, "GROQ_API_KEY"),
        (404, AIConfigurationError, 503, "GROQ_MODEL"),
        (429, AIQuotaError, 429, "quota Groq"),
        (413, AIQuotaError, 429, "quota Groq"),
        (503, LLMProviderError, 503, "Groq est momentanément indisponible"),
    ],
)
async def test_http_errors_become_clear_messages(status, expected, code, fragment):
    provider = _provider(lambda request: httpx.Response(status, json={"error": {"message": "x"}}))

    with pytest.raises(expected) as raised:
        await provider.complete(MESSAGES, 0.3, 1000)

    assert raised.value.status_code == code
    assert fragment in raised.value.message


async def test_timeout_and_empty_answer():
    def too_slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("trop long", request=request)

    with pytest.raises(LLMProviderError) as raised:
        await _provider(too_slow).complete(MESSAGES, 0.3, 1000)
    assert raised.value.status_code == 504

    empty = {**ANSWER, "choices": [{"message": {"content": ""}}]}
    with pytest.raises(AIEmptyResponseError):
        await _provider(lambda request: httpx.Response(200, json=empty)).complete(
            MESSAGES, 0.3, 1000
        )


async def test_chain_reaches_groq_when_gemini_is_down():
    class _Down:
        name, model = "gemini", "gemini-4-hydrogen"

        async def complete(self, *args, **kwargs):
            raise LLMProviderError("saturé", status_code=503)

    groq = _provider(lambda request: httpx.Response(200, json=ANSWER))

    result = await ProviderChain([_Down(), _Down(), groq]).complete(MESSAGES, 0.3, 1000, SCHEMA)

    assert (result.provider, result.model) == ("groq", "openai/gpt-oss-120b")


GROQ_MINUTE_LIMIT = {
    "error": {
        "message": "Rate limit reached for model `openai/gpt-oss-120b` on tokens per minute "
        "(TPM): Limit 8000, Used 7140, Requested 2397. Please try again in 11.5275s.",
        "code": "rate_limit_exceeded",
    }
}


@pytest.fixture
def pauses(monkeypatch):
    """Remplace l'attente réelle de la chaîne par un simple relevé des durées."""
    recorded: list[float] = []

    async def _sleep(seconds: float) -> None:
        recorded.append(seconds)

    monkeypatch.setattr("app.ai.providers.asyncio.sleep", _sleep)
    return recorded


async def test_minute_limit_carries_the_announced_delay():
    provider = _provider(lambda request: httpx.Response(429, json=GROQ_MINUTE_LIMIT))
    with pytest.raises(AIQuotaError) as caught:
        await provider.complete(MESSAGES, 0.3, 1000)
    assert caught.value.retry_after == pytest.approx(11.5275)

    header = _provider(
        lambda request: httpx.Response(429, json={"error": "x"}, headers={"retry-after": "7"})
    )
    with pytest.raises(AIQuotaError) as caught:
        await header.complete(MESSAGES, 0.3, 1000)
    assert caught.value.retry_after == 7.0


async def test_chain_waits_for_a_minute_limit_then_succeeds(pauses):
    answers = iter(
        [httpx.Response(429, json=GROQ_MINUTE_LIMIT), httpx.Response(200, json=ANSWER)]
    )
    chain = ProviderChain([_provider(lambda request: next(answers))])

    result = await chain.complete(MESSAGES, 0.3, 1000, SCHEMA)

    assert result.provider == "groq"
    assert len(pauses) == 1 and 12.0 <= pauses[0] <= 13.6


async def test_chain_does_not_wait_for_a_long_quota(pauses):
    day_limit = {"error": {"message": "Rate limit reached. Please try again in 7m12s."}}
    calls: list[int] = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429, json=day_limit)

    with pytest.raises(AIQuotaError):
        await ProviderChain([_provider(handler)]).complete(MESSAGES, 0.3, 1000, SCHEMA)

    assert pauses == [] and len(calls) == 1


async def test_chain_gives_up_after_a_few_rounds(pauses):
    calls: list[int] = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429, json=GROQ_MINUTE_LIMIT)

    with pytest.raises(AIQuotaError):
        await ProviderChain([_provider(handler)], max_rounds=3).complete(
            MESSAGES, 0.3, 1000, SCHEMA
        )

    assert len(calls) == 3 and len(pauses) == 2


async def test_chain_stops_waiting_when_the_time_budget_is_spent(pauses):
    provider = _provider(lambda request: httpx.Response(429, json=GROQ_MINUTE_LIMIT))

    with pytest.raises(AIQuotaError):
        await ProviderChain([provider], max_total_wait=30.0).complete(MESSAGES, 0.3, 1000, SCHEMA)

    assert len(pauses) == 2 and sum(pauses) <= 30.0


def test_providers_without_a_key_are_skipped(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "g")
    monkeypatch.setattr(settings, "gemini_model", "gemini-4-hydrogen")
    monkeypatch.setattr(settings, "gemini_fallback_model", "gemini-3.8-flash")
    monkeypatch.setattr(settings, "groq_api_key", "q")
    monkeypatch.setattr(settings, "groq_model", "openai/gpt-oss-120b")
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    monkeypatch.setattr(settings, "openrouter_model", "un-modele:free")

    monkeypatch.setattr(settings, "llm_provider_order", "gemini,groq,openrouter")
    order = [(p.name, p.model) for p in build_providers(settings)]
    assert order == [
        ("gemini", "gemini-4-hydrogen"),
        ("gemini", "gemini-3.8-flash"),
        ("groq", "openai/gpt-oss-120b"),
    ]

    monkeypatch.setattr(settings, "openrouter_api_key", "o")
    assert [p.name for p in build_providers(settings)][-1] == "openrouter"
    monkeypatch.setattr(settings, "groq_api_key", None)
    assert [p.name for p in build_providers(settings)] == ["gemini", "gemini", "openrouter"]


def test_default_chain_starts_with_groq_and_ends_with_openrouter(monkeypatch):
    """Ordre retenu après comparaison : Groq, Gemini, repli Gemini, OpenRouter."""
    from app.core.config import Settings

    defaults = Settings.model_fields
    assert defaults["llm_provider_order"].default == "groq,gemini,openrouter"
    assert defaults["gemini_model"].default == "gemini-3.8-flash"
    assert "hydrogen" not in defaults["gemini_fallback_model"].default

    settings = get_settings()
    for name, value in {
        "gemini_api_key": "g", "gemini_model": "gemini-3.8-flash",
        "gemini_fallback_model": "gemini-3.5-flash-lite", "groq_api_key": "q",
        "groq_model": "openai/gpt-oss-120b", "openrouter_api_key": "o",
        "openrouter_model": "un-modele:free", "llm_provider_order": "groq,gemini,openrouter",
    }.items():  # fmt: skip
        monkeypatch.setattr(settings, name, value)
    assert [(p.name, p.model) for p in build_providers(settings)] == [
        ("groq", "openai/gpt-oss-120b"),
        ("gemini", "gemini-3.8-flash"),
        ("gemini", "gemini-3.5-flash-lite"),
        ("openrouter", "un-modele:free"),
    ]

    # Le modèle payant se remet en tête par la configuration seule.
    monkeypatch.setattr(settings, "llm_provider_order", "gemini,groq,openrouter")
    monkeypatch.setattr(settings, "gemini_model", "gemini-4-hydrogen")
    monkeypatch.setattr(settings, "gemini_fallback_model", "gemini-3.8-flash")
    assert [p.model for p in build_providers(settings)][:2] == [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
    ]
    # Un nom oublié dans la liste reste dans la chaîne, après les autres.
    monkeypatch.setattr(settings, "llm_provider_order", "groq")
    assert [p.name for p in build_providers(settings)][0] == "groq"
    assert len(build_providers(settings)) == 4
