"""Fournisseurs LLM et chaîne de secours.

`LLMProvider` est l'interface commune. `GeminiProvider` appelle l'API Gemini avec le
SDK officiel `google-genai` (API Interactions). `ProviderChain` essaie les fournisseurs
dans l'ordre et passe au suivant quand l'un est saturé (503), hors quota (429) ou trop
lent (délai dépassé). Clés et noms de modèles viennent de la configuration (.env).
"""

import asyncio
import logging
import random
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import httpx

from app.ai.errors import (
    AIConfigurationError,
    AIEmptyResponseError,
    AIQuotaError,
    LLMProviderError,
)
from app.core.config import get_settings

logger = logging.getLogger(__name__)

Message = dict[str, str]  # {"role": "system" | "user" | "assistant", "content": "..."}


@dataclass(frozen=True)
class LLMResult:
    text: str
    prompt_tokens: int
    completion_tokens: int
    model: str
    provider: str = ""  # fournisseur qui a réellement répondu (journal llm_calls)


class LLMProvider(ABC):
    name: str

    @abstractmethod
    async def complete(
        self,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResult:
        """Envoie la conversation au modèle et renvoie sa réponse texte.

        `json_schema` (facultatif) demande au modèle une sortie JSON conforme."""


# --------------------------------------------------------------------------- #
# Coût estimé
# --------------------------------------------------------------------------- #
# Prix publics de l'offre payante, en dollars par million de jetons (entrée, sortie),
# relevés le 2026-12-11 sur https://aistudio.google.com/docs/pricing. Le prix de sortie
# inclut les jetons de réflexion. Sur l'offre gratuite, le coût réel est nul.
# gemini-3.8-flash : tarif valable jusqu'au 2026-12-31 (1,50 / 7,50 ensuite).
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "gemini-4-carbon": (4.00, 20.00),
    "gemini-4-neon": (3.00, 15.00),
    "gemini-4-hydrogen": (1.50, 7.50),
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    # Groq, tarif payant (https://console.groq.com/docs/models) ; nul sur l'offre gratuite.
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
}


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Coût estimé en dollars ; 0 pour un modèle dont le prix n'est pas connu ici."""
    input_price, output_price = PRICES_PER_MTOK.get(model, (0.0, 0.0))
    return (prompt_tokens * input_price + completion_tokens * output_price) / 1_000_000


# --------------------------------------------------------------------------- #
# Google Gemini
# --------------------------------------------------------------------------- #
# Codes renvoyés par l'API quand la génération est bloquée (voir /docs/api-errors).
_BLOCKED_CODES = {
    "safety",
    "recitation",
    "language",
    "prohibited_content",
    "spii",
    "blocklist",
    "content_blocked",
}
_ROLE_LABELS = {"user": "Demande", "assistant": "Ta réponse précédente"}


def _as_input(messages: list[Message]) -> str:
    """Conversation hors message système, en un seul texte.

    Un échange à plusieurs tours (demande de réparation) est aplati, chaque tour
    étant annoncé par son rôle."""
    turns = [m for m in messages if m["role"] != "system"]
    if len(turns) == 1:
        return turns[0]["content"]
    return "\n\n".join(
        f"### {_ROLE_LABELS.get(turn['role'], turn['role'])}\n{turn['content']}" for turn in turns
    )


def _status_code(error: Exception) -> int | None:
    """Code HTTP porté par une erreur du SDK (`status_code` ou `code` selon la classe)."""
    for attribute in ("status_code", "code"):
        value = getattr(error, attribute, None)
        if isinstance(value, int):
            return value
    return None


_RETRY_HINT = re.compile(r"try again in\s+(?:(\d+)m)?\s*(?:([\d.]+)(ms|s))?", re.IGNORECASE)


def _retry_after(error: Exception) -> float | None:
    """Délai (secondes) annoncé par le fournisseur : en-tête Retry-After, sinon la
    phrase « try again in 11.5s » du message. None si rien n'est annoncé."""
    header = getattr(error, "retry_after_header", None)
    if header:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass
    match = _RETRY_HINT.search(str(error))
    if not match or not (match.group(1) or match.group(2)):
        return None
    seconds = int(match.group(1) or 0) * 60.0
    if match.group(2):
        value = float(match.group(2))
        seconds += value / 1000 if match.group(3).lower() == "ms" else value
    return seconds


def _translate(
    error: Exception,
    model: str,
    label: str = "Gemini",
    key_var: str = "GEMINI_API_KEY",
    model_var: str = "GEMINI_MODEL",
) -> Exception:
    """Erreur du SDK ou du réseau -> erreur de la couche IA, avec un message affichable."""
    status = _status_code(error)
    if status in (401, 403):
        return AIConfigurationError(
            f"La clé d'API {label} est refusée (invalide, expirée ou bloquée). Vérifiez {key_var}."
        )
    if status == 402:
        return AIConfigurationError(
            f"Le compte associé à la clé {label} exige un moyen de paiement ou des crédits."
        )
    if status == 404:
        return AIConfigurationError(
            f"Le modèle « {model} » est introuvable chez {label}. Vérifiez {model_var}."
        )
    if status in (413, 429):  # 413 : demande plus grosse que le quota de jetons par minute
        return AIQuotaError(
            f"Le quota {label} est dépassé (limite par minute ou quota du jour). "
            "Patientez un instant avant de réessayer.",
            retry_after=_retry_after(error),
        )
    if status in (408, 504) or isinstance(error, httpx.TimeoutException | TimeoutError):
        return LLMProviderError(f"{label} n'a pas répondu à temps. Réessayez.", status_code=504)
    if status is not None and status >= 500:
        return LLMProviderError(
            f"{label} est momentanément indisponible. Réessayez dans un instant.",
            status_code=503,
        )
    if status is not None:
        return LLMProviderError(f"{label} a refusé la demande (erreur {status}).")
    name = type(error).__name__
    if "Timeout" in name:
        return LLMProviderError(f"{label} n'a pas répondu à temps. Réessayez.", status_code=504)
    if isinstance(error, httpx.TransportError) or "Connection" in name:
        return LLMProviderError(
            f"Impossible de joindre {label}. Vérifiez la connexion réseau du serveur.",
            status_code=503,
        )
    return LLMProviderError(f"L'appel à {label} a échoué de façon inattendue.")


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(
        self, api_key: str, model: str, thinking_level: str = "low", timeout: float = 40.0
    ) -> None:
        from google import genai
        from google.genai import types

        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout * 1000),  # millisecondes
                # Une seule tentative par modèle : le nouvel essai se fait sur le
                # fournisseur suivant de la chaîne, sans attendre le même modèle saturé.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        self.model = model
        self.thinking_level = thinking_level

    def _request(
        self, messages: list[Message], max_tokens: int, json_schema: dict[str, Any] | None
    ) -> dict[str, Any]:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        request: dict[str, Any] = {
            "model": self.model,
            "input": _as_input(messages),
            # `temperature` n'est pas transmis : les modèles Gemini 4 l'ignorent et l'API
            # annonce qu'elle le refusera. La profondeur se règle par `thinking_level`.
            "generation_config": {
                "max_output_tokens": max_tokens,
                "thinking_level": self.thinking_level,
            },
            "store": False,  # aucune conversation conservée côté Google
        }
        if system:
            request["system_instruction"] = system
        if json_schema is not None:
            request["response_format"] = {
                "type": "text",
                "mime_type": "application/json",
                "schema": json_schema,
            }
        return request

    async def complete(
        self,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResult:
        request = self._request(messages, max_tokens, json_schema)
        try:
            interaction = await self._client.aio.interactions.create(**request)
        except Exception as error:  # le SDK a plusieurs hiérarchies d'erreurs : on trie par code
            # Trace côté serveur pour le diagnostic ; le message du SDK ne contient pas la clé.
            logger.warning(
                "Appel Gemini en échec (%s, modèle %s, code %s) : %s",
                type(error).__name__,
                self.model,
                _status_code(error),
                str(error)[:300],
            )
            raise _translate(error, self.model) from error

        codes = {str(item.code) for item in (interaction.errors or []) if item.code}
        if codes & _BLOCKED_CODES:
            raise LLMProviderError(
                "Gemini a bloqué cette demande (filtre de contenu). Reformulez le brief."
            )
        text = (interaction.output_text or "").strip()
        if interaction.status == "incomplete" and not text:
            raise AIEmptyResponseError(
                "Gemini a atteint sa limite de longueur avant de répondre. Réessayez."
            )
        if interaction.status in ("failed", "cancelled", "budget_exceeded"):
            raise LLMProviderError(
                f"Gemini n'a pas terminé la génération (état : {interaction.status})."
            )
        if not text:
            raise AIEmptyResponseError("Gemini a renvoyé une réponse vide. Réessayez.")

        usage = interaction.usage
        prompt_tokens = (usage.total_input_tokens or 0) if usage else 0
        output_tokens = (usage.total_output_tokens or 0) if usage else 0
        thought_tokens = (usage.total_thought_tokens or 0) if usage else 0
        total_tokens = (usage.total_tokens or 0) if usage else 0
        # Jetons facturés en sortie = réponse + réflexion. Le total de l'API fait foi.
        completion_tokens = max(output_tokens + thought_tokens, total_tokens - prompt_tokens)
        return LLMResult(
            text=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            model=str(interaction.model or self.model),
            provider=self.name,
        )


# --------------------------------------------------------------------------- #
# Fournisseurs compatibles OpenAI (Groq, OpenRouter…)
# --------------------------------------------------------------------------- #
class _HTTPStatusError(Exception):
    def __init__(self, status_code: int, detail: str, retry_after: str | None = None) -> None:
        super().__init__(f"HTTP {status_code} : {detail}")
        self.status_code = status_code
        self.retry_after_header = retry_after


class GenericOpenAIProvider(LLMProvider):
    """Toute API « chat completions » compatible OpenAI : adresse, clé et modèle
    viennent de la configuration. Sert aux fournisseurs gratuits de secours."""

    def __init__(
        self,
        *,
        name: str,
        label: str,
        base_url: str,
        api_key: str,
        model: str,
        key_var: str,
        model_var: str,
        timeout: float = 40.0,
        max_output_tokens: int = 4000,
        json_mode: str = "json_object",  # json_object | json_schema | none
        reasoning_effort: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self.label = label
        self.model = model
        self.key_var = key_var
        self.model_var = model_var
        self.max_output_tokens = max_output_tokens
        self.json_mode = json_mode
        self.reasoning_effort = reasoning_effort
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(timeout, connect=10.0),
            transport=transport,
        )

    def _request(
        self,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        json_schema: dict[str, Any] | None,
    ) -> dict[str, Any]:
        request: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            # Les offres gratuites comptent la sortie demandée dans le quota par minute.
            "max_tokens": min(max_tokens, self.max_output_tokens),
        }
        if self.reasoning_effort:
            request["reasoning_effort"] = self.reasoning_effort
        if json_schema is not None and self.json_mode == "json_schema":
            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reponse", "schema": json_schema},
            }
        elif json_schema is not None and self.json_mode == "json_object":
            request["response_format"] = {"type": "json_object"}
        return request

    async def complete(
        self,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResult:
        request = self._request(messages, temperature, max_tokens, json_schema)
        try:
            response = await self._client.post("/chat/completions", json=request)
            if response.status_code >= 400:
                raise _HTTPStatusError(
                    response.status_code,
                    response.text[:400],
                    response.headers.get("retry-after"),
                )
            data = response.json()
        except Exception as error:
            logger.warning(
                "Appel %s en échec (%s, modèle %s, code %s) : %s",
                self.label,
                type(error).__name__,
                self.model,
                _status_code(error),
                str(error)[:300],
            )
            raise _translate(error, self.model, self.label, self.key_var, self.model_var) from error

        choices = data.get("choices") or [{}]
        text = ((choices[0].get("message") or {}).get("content") or "").strip()
        if not text:
            raise AIEmptyResponseError(f"{self.label} a renvoyé une réponse vide. Réessayez.")
        usage = data.get("usage") or {}
        return LLMResult(
            text=text,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            model=str(data.get("model") or self.model),
            provider=self.name,
        )


# --------------------------------------------------------------------------- #
# Chaîne de secours
# --------------------------------------------------------------------------- #
def _should_fail_over(error: Exception) -> bool:
    """Saturation (503), quota (429) ou délai dépassé (504) : le fournisseur suivant peut
    répondre. Une clé refusée ou une demande bloquée ne se rattrapent pas ainsi."""
    return isinstance(error, LLMProviderError) and error.status_code in (429, 503, 504)


class ProviderChain(LLMProvider):
    """Essaie les fournisseurs dans l'ordre ; le premier qui répond gagne.

    Un fournisseur qui vient d'échouer est mis de côté pendant `cooldown` secondes, pour
    ne pas faire attendre chaque demande sur un service en panne. S'ils sont tous de
    côté, ils sont tous réessayés.

    Une limite « par minute » n'est pas une panne : si tous ont échoué et que l'un
    annonce un délai court (`max_wait` au plus), la chaîne patiente puis refait un tour,
    tant que l'attente cumulée reste sous `max_total_wait` (et `max_rounds` tours)."""

    name = "chain"

    def __init__(
        self,
        providers: list[LLMProvider],
        attempt_timeout: float = 40.0,
        cooldown: float = 120.0,
        grace: float = 5.0,
        max_wait: float = 25.0,
        max_total_wait: float = 75.0,
        max_rounds: int = 8,
    ) -> None:
        if not providers:
            raise ValueError("ProviderChain exige au moins un fournisseur")
        self.providers = providers
        self.attempt_timeout = attempt_timeout
        self.cooldown = cooldown
        # Marge laissée au fournisseur pour signaler lui-même son délai dépassé.
        self.grace = grace
        self.max_wait = max_wait
        self.max_total_wait = max_total_wait
        self.max_rounds = max_rounds
        self._resting_until: dict[int, float] = {}

    @property
    def model(self) -> str:
        return getattr(self.providers[0], "model", "?")

    def describe(self) -> list[str]:
        return [f"{p.name}:{getattr(p, 'model', '?')}" for p in self.providers]

    def _candidates(self) -> list[tuple[int, LLMProvider]]:
        now = time.monotonic()
        indexed = list(enumerate(self.providers))
        available = [(i, p) for i, p in indexed if self._resting_until.get(i, 0.0) <= now]
        return available or indexed

    def _short_wait(self, error: Exception) -> float | None:
        """Délai annoncé par le fournisseur, s'il est assez court pour patienter."""
        wait = getattr(error, "retry_after", None)
        if wait is None or wait > self.max_wait:
            return None
        return wait

    async def complete(
        self,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResult:
        last_error: Exception | None = None
        waited = 0.0
        for round_number in range(1, self.max_rounds + 1):
            waits: list[float] = []
            for index, provider in self._candidates():
                rest = self.cooldown
                try:
                    result = await asyncio.wait_for(
                        provider.complete(messages, temperature, max_tokens, json_schema),
                        timeout=self.attempt_timeout + self.grace,
                    )
                except TimeoutError:
                    last_error = LLMProviderError(
                        "L'IA n'a pas répondu à temps. Réessayez.", status_code=504
                    )
                except Exception as error:
                    if not _should_fail_over(error):
                        raise
                    last_error = error
                    wait = self._short_wait(error)
                    if wait is not None:
                        waits.append(wait)
                        rest = wait  # limite par minute : disponible dès le délai écoulé
                else:
                    self._resting_until.pop(index, None)
                    return result
                self._resting_until[index] = time.monotonic() + rest
                logger.warning(
                    "Fournisseur %s (%s) indisponible : passage au suivant",
                    provider.name,
                    getattr(provider, "model", "?"),
                )
            if not waits or round_number == self.max_rounds:
                break
            # Petit décalage aléatoire : les appels parallèles ne repartent pas ensemble.
            pause = min(waits) + random.uniform(0.5, 2.0)
            if waited + pause > self.max_total_wait:
                break
            waited += pause
            logger.warning("Limite par minute atteinte : nouvel essai dans %.1f s", pause)
            await asyncio.sleep(pause)
        assert last_error is not None
        raise last_error


# --------------------------------------------------------------------------- #
# Sélection par la configuration
# --------------------------------------------------------------------------- #
def _gemini_providers(settings) -> list[LLMProvider]:
    if not settings.gemini_api_key:
        return []
    models = [settings.gemini_model]
    fallback = (settings.gemini_fallback_model or "").strip()
    if fallback and fallback != settings.gemini_model:
        models.append(fallback)
    return [
        GeminiProvider(
            api_key=settings.gemini_api_key,
            model=model,
            thinking_level=settings.gemini_thinking_level,
            timeout=settings.llm_attempt_timeout_seconds,
        )
        for model in models
    ]


def _openai_compatible_providers(settings) -> list[LLMProvider]:
    """Groq puis OpenRouter. Un fournisseur sans clé ou sans modèle est ignoré."""
    candidates = [
        ("groq", "Groq", settings.groq_api_key, settings.groq_base_url, settings.groq_model,
         settings.groq_max_output_tokens, settings.groq_json_mode, settings.groq_reasoning_effort),
        ("openrouter", "OpenRouter", settings.openrouter_api_key, settings.openrouter_base_url,
         settings.openrouter_model, settings.openrouter_max_output_tokens,
         settings.openrouter_json_mode, None),
    ]  # fmt: skip
    providers: list[LLMProvider] = []
    for name, label, api_key, base_url, model, max_tokens, json_mode, effort in candidates:
        if not (api_key or "").strip() or not (model or "").strip():
            continue
        providers.append(
            GenericOpenAIProvider(
                name=name,
                label=label,
                base_url=base_url,
                api_key=api_key.strip(),
                model=model.strip(),
                key_var=f"{name.upper()}_API_KEY",
                model_var=f"{name.upper()}_MODEL",
                timeout=settings.llm_attempt_timeout_seconds,
                max_output_tokens=max_tokens,
                json_mode=json_mode,
                reasoning_effort=(effort or "").strip() or None,
            )
        )
    return providers


def build_providers(settings) -> list[LLMProvider]:
    """Fournisseurs configurés, dans l'ordre de LLM_PROVIDER_ORDER (par défaut
    Groq -> Gemini principal -> Gemini de repli -> OpenRouter). Un nom absent de la
    liste est essayé après les autres ; un nom inconnu est ignoré."""
    available = [*_gemini_providers(settings), *_openai_compatible_providers(settings)]
    wanted = [name.strip().lower() for name in settings.llm_provider_order.split(",")]
    rank = {name: index for index, name in reversed(list(enumerate(wanted))) if name}
    return sorted(available, key=lambda provider: rank.get(provider.name, len(wanted)))


@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    providers = build_providers(settings)
    if not providers:
        raise AIConfigurationError(
            "L'IA n'est pas configurée : ajoutez votre clé dans GEMINI_API_KEY (fichier .env), "
            "puis redémarrez le service api."
        )
    return ProviderChain(
        providers,
        attempt_timeout=settings.llm_attempt_timeout_seconds,
        cooldown=settings.llm_provider_cooldown_seconds,
    )
