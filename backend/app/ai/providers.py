"""Fournisseur LLM : Google Gemini, seul modèle de langage de la plateforme.

`LLMProvider` est l'interface commune ; `GeminiProvider` appelle l'API Gemini avec
le SDK officiel `google-genai` (API Interactions). La clé (GEMINI_API_KEY) et le
modèle (GEMINI_MODEL) viennent de la configuration : rien n'est écrit en dur ici.
"""

import logging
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


def _translate(error: Exception, model: str) -> Exception:
    """Erreur du SDK ou du réseau -> erreur de la couche IA, avec un message affichable."""
    status = _status_code(error)
    if status in (401, 403):
        return AIConfigurationError(
            "La clé d'API Gemini est refusée (invalide, expirée ou bloquée). "
            "Vérifiez GEMINI_API_KEY."
        )
    if status == 402:
        return AIConfigurationError(
            "Le compte Google associé à la clé Gemini exige un moyen de paiement actif."
        )
    if status == 404:
        return AIConfigurationError(
            f"Le modèle « {model} » est introuvable. Vérifiez GEMINI_MODEL."
        )
    if status == 429:
        return AIQuotaError(
            "Le quota Gemini est dépassé (limite par minute ou quota du jour). "
            "Patientez un instant, ou vérifiez le quota de votre clé dans Google AI Studio."
        )
    if status == 504 or isinstance(error, httpx.TimeoutException | TimeoutError):
        return LLMProviderError("Gemini n'a pas répondu à temps. Réessayez.", status_code=504)
    if status is not None and status >= 500:
        return LLMProviderError(
            "Gemini est momentanément indisponible. Réessayez dans un instant.", status_code=503
        )
    if status is not None:
        return LLMProviderError(f"Gemini a refusé la demande (erreur {status}).")
    name = type(error).__name__
    if "Timeout" in name:
        return LLMProviderError("Gemini n'a pas répondu à temps. Réessayez.", status_code=504)
    if isinstance(error, httpx.TransportError) or "Connection" in name:
        return LLMProviderError(
            "Impossible de joindre Gemini. Vérifiez la connexion réseau du serveur.",
            status_code=503,
        )
    return LLMProviderError("L'appel à Gemini a échoué de façon inattendue.")


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(
        self, api_key: str, model: str, thinking_level: str = "low", timeout: float = 60.0
    ) -> None:
        from google import genai
        from google.genai import types

        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout * 1000),  # millisecondes
                # 2 tentatives = 1 nouvel essai automatique (erreur réseau, 429, 5xx).
                retry_options=types.HttpRetryOptions(attempts=2),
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
        )


# --------------------------------------------------------------------------- #
# Sélection par la configuration
# --------------------------------------------------------------------------- #
@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise AIConfigurationError(
            "L'IA n'est pas configurée : ajoutez votre clé dans GEMINI_API_KEY (fichier .env), "
            "puis redémarrez le service api."
        )
    return GeminiProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        thinking_level=settings.gemini_thinking_level,
        timeout=settings.llm_timeout_seconds,
    )
