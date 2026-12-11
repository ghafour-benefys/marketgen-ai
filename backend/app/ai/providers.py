"""Fournisseurs LLM.

`LLMProvider` est l'interface commune. `AnthropicProvider` appelle l'API Claude ;
`FakeProvider` renvoie des réponses JSON fixes (tests, démonstration hors ligne).
Le fournisseur actif est choisi par LLM_PROVIDER / LLM_API_KEY / LLM_MODEL.
"""

import asyncio
import json
import re
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from app.ai.errors import AIConfigurationError, LLMProviderError
from app.core.config import get_settings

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
        self, messages: list[Message], temperature: float, max_tokens: int
    ) -> LLMResult:
        """Envoie la conversation au modèle et renvoie sa réponse texte."""


# --------------------------------------------------------------------------- #
# Coût estimé
# --------------------------------------------------------------------------- #
# Prix publics en dollars par million de jetons (entrée, sortie), au 2026-11.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.00, 40.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.00, 5.00),
}


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Coût estimé en dollars ; 0 pour un modèle dont le prix n'est pas connu ici."""
    input_price, output_price = PRICES_PER_MTOK.get(model, (0.0, 0.0))
    return (prompt_tokens * input_price + completion_tokens * output_price) / 1_000_000


# --------------------------------------------------------------------------- #
# Anthropic (Claude)
# --------------------------------------------------------------------------- #
# Modèles à réflexion adaptative : ils refusent `temperature` (erreur 400).
_ADAPTIVE_THINKING = (
    "claude-fable",
    "claude-mythos",
    "claude-opus-5",
    "claude-opus-4-8",
    "claude-opus-4-7",
    "claude-opus-4-6",
    "claude-sonnet-5",
    "claude-sonnet-4-6",
    "claude-haiku-5",
)
# Modèles qui acceptent le repli côté serveur en cas de refus (`fallbacks`).
_SERVER_FALLBACK = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-1", "claude-fable-5-2")
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, effort: str = "low", timeout: float = 60.0):
        import anthropic  # import tardif : inutile avec FakeProvider

        self._anthropic = anthropic
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=1)
        self.model = model
        self.effort = effort

    def _request(
        self, messages: list[Message], temperature: float, max_tokens: int
    ) -> dict[str, Any]:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [m for m in messages if m["role"] != "system"],
        }
        if system:
            request["system"] = system
        if self.model.startswith(_ADAPTIVE_THINKING):
            # Sur ces modèles la profondeur se règle par `effort` ; `temperature` est
            # refusé par l'API et n'est donc pas transmis.
            request["thinking"] = {"type": "adaptive"}
            request["output_config"] = {"effort": self.effort}
        else:
            request["temperature"] = temperature
        return request

    async def complete(
        self, messages: list[Message], temperature: float, max_tokens: int
    ) -> LLMResult:
        anthropic = self._anthropic
        request = self._request(messages, temperature, max_tokens)
        try:
            if self.model.startswith(_SERVER_FALLBACK):
                # En cas de refus du modèle principal, l'API rejoue la requête sur un
                # modèle de repli dans le même appel.
                response = await self._client.beta.messages.create(
                    betas=[_FALLBACK_BETA], fallbacks="default", **request
                )
            else:
                response = await self._client.messages.create(**request)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise AIConfigurationError(
                "La clé d'API du fournisseur IA est refusée. Vérifiez LLM_API_KEY."
            ) from exc
        except anthropic.NotFoundError as exc:
            raise AIConfigurationError(
                f"Le modèle « {self.model} » est introuvable. Vérifiez LLM_MODEL."
            ) from exc
        except anthropic.RateLimitError as exc:
            raise LLMProviderError(
                "Le fournisseur IA limite temporairement les demandes. Réessayez dans un instant.",
                status_code=503,
            ) from exc
        except anthropic.APITimeoutError as exc:
            raise LLMProviderError(
                "Le fournisseur IA n'a pas répondu à temps.", status_code=504
            ) from exc
        except anthropic.APIStatusError as exc:
            status = 503 if exc.status_code >= 500 else 502
            raise LLMProviderError(
                f"Le fournisseur IA a renvoyé une erreur ({exc.status_code}).", status_code=status
            ) from exc
        except anthropic.APIConnectionError as exc:
            raise LLMProviderError(
                "Impossible de joindre le fournisseur IA.", status_code=503
            ) from exc

        if response.stop_reason == "refusal":
            raise LLMProviderError("Le modèle a refusé de traiter cette demande.")
        text = "".join(block.text for block in response.content if block.type == "text")
        return LLMResult(
            text=text,
            prompt_tokens=response.usage.input_tokens,
            completion_tokens=response.usage.output_tokens,
            model=response.model,
        )


# --------------------------------------------------------------------------- #
# Fournisseur factice
# --------------------------------------------------------------------------- #
_SAMPLES: dict[str, dict[str, str]] = {
    "fr": {
        "hook": "Exemple de démonstration : votre peau mérite mieux qu'une routine au hasard.",
        "body": "Ceci est un contenu factice produit par FakeProvider. Il montre la structure "
        "attendue : une accroche, un développement en quelques phrases, puis un appel à l'action.",
        "cta": "Découvrez la gamme",
        "scene": "Plan rapproché sur le produit, texte à l'écran.",
    },
    "en": {
        "hook": "Demo sample: your skin deserves better than a random routine.",
        "body": "This is placeholder content produced by FakeProvider. It shows the expected "
        "structure: a hook, a short development, then a call to action.",
        "cta": "Discover the range",
        "scene": "Close-up on the product, on-screen text.",
    },
    "ar": {
        "hook": "مثال تجريبي: بشرتك تستحق أكثر من روتين عشوائي.",
        "body": "هذا محتوى تجريبي من FakeProvider يوضح البنية المتوقعة: جملة افتتاحية، "
        "ثم شرح قصير، ثم دعوة إلى اتخاذ إجراء.",
        "cta": "اكتشفي المجموعة",
        "scene": "لقطة قريبة للمنتج مع نص على الشاشة.",
    },
    "darija": {
        "hook": "مثال تجريبي: البشرة ديالك تستاهل كثر من روتين عشوائي.",
        "body": "هادا محتوى تجريبي من FakeProvider كيبيّن الشكل المطلوب: جملة كتجبد الانتباه، "
        "شرح قصير، ومن بعد دعوة باش تدير شي حاجة.",
        "cta": "كتاشفي المجموعة",
        "scene": "لقطة قريبة على المنتوج مع كتابة فالشاشة.",
    },
}
_VARIANT_PREFIX = {
    "emotional": {"fr": "Émotion", "en": "Emotion", "ar": "عاطفي", "darija": "عاطفي"},
    "informative": {
        "fr": "Information",
        "en": "Information",
        "ar": "معلوماتي",
        "darija": "معلوماتي",
    },
    "promotional": {"fr": "Offre", "en": "Offer", "ar": "عرض", "darija": "عرض"},
}
_FAKE_BRAND_BRIEF = {
    "style_summary": "Exemple de démonstration : une marque proche de ses clientes, "
    "qui explique simplement et valorise le naturel.",
    "tone_guidelines": [
        "Tutoyer ou vouvoyer de façon constante selon la plateforme.",
        "Privilégier des phrases courtes et concrètes.",
        "Appuyer chaque promesse sur un bénéfice vérifiable.",
    ],
    "vocabulary_to_use": ["naturel", "éclat", "routine", "douceur"],
    "vocabulary_to_avoid": ["miracle", "anti-âge", "chimique"],
    "content_strategies": [
        {
            "name": "Pédagogie de la routine",
            "description": "Expliquer les gestes et les ingrédients, étape par étape.",
            "example_topics": ["Routine du matin en 3 gestes", "À quoi sert un sérum ?"],
        },
        {
            "name": "Preuve par les clientes",
            "description": "Mettre en avant des témoignages et des avant/après honnêtes.",
            "example_topics": ["Le retour de Salma après 30 jours", "Vos questions, nos réponses"],
        },
        {
            "name": "Coulisses de la marque",
            "description": "Montrer la fabrication, l'origine des ingrédients et l'équipe.",
            "example_topics": ["D'où vient notre huile d'argan", "Une journée à l'atelier"],
        },
    ],
}


def _tag(prompt: str, name: str, default: str) -> str:
    match = re.search(rf"<{name}>\s*([^<]+?)\s*</{name}>", prompt)
    return match.group(1) if match else default


def _fake_variant(platform: str, variant_type: str, language: str) -> dict[str, Any]:
    sample = _SAMPLES.get(language, _SAMPLES["fr"])
    prefix = _VARIANT_PREFIX.get(variant_type, {}).get(language, variant_type)
    variant: dict[str, Any] = {
        "platform": platform,
        "variant_type": variant_type,
        "hook": f"{prefix} — {sample['hook']}"[:90],
        "body": sample["body"],
        "cta": sample["cta"],
        "hashtags": [],
    }
    if platform == "email":
        variant["email_subject"] = f"{prefix} — {sample['cta']}"[:60]
        variant["email_preview"] = sample["hook"][:100]
    else:
        count = {"instagram": 9, "facebook": 2, "linkedin": 4, "tiktok": 4}.get(platform, 3)
        variant["hashtags"] = [f"demo{index}" for index in range(1, count + 1)]
    if platform == "tiktok":
        variant["video_script"] = [f"{index}. {sample['scene']}" for index in range(1, 4)]
    return variant


@dataclass
class FakeProvider(LLMProvider):
    """Aucun appel réseau.

    Sans réponses scriptées, renvoie un JSON valide adapté au prompt reçu (tâche,
    plateforme, variantes et langue y sont lues entre balises). `responses` impose
    les prochaines réponses, dans l'ordre : utile pour tester un JSON invalide ou
    un texte trop long. `calls` garde la trace de chaque appel.
    """

    responses: Iterable[str] = ()
    delay: float = 0.0
    model: str = "fake-model"
    name: str = "fake"
    calls: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._queue: deque[str] = deque(self.responses)

    def queue(self, *responses: str) -> None:
        self._queue.extend(responses)

    def _canned(self, messages: list[Message]) -> str:
        prompt = "\n".join(message["content"] for message in messages)
        task = _tag(prompt, "tache", "generate_post")
        if task == "brand_brief":
            return json.dumps(_FAKE_BRAND_BRIEF, ensure_ascii=False)
        platform = _tag(prompt, "plateforme", "instagram")
        language = _tag(prompt, "langue", "fr")
        variant_types = [
            item.strip()
            for item in _tag(prompt, "variantes", "emotional,informative,promotional").split(",")
        ]
        variants = [_fake_variant(platform, variant, language) for variant in variant_types]
        return json.dumps({"variants": variants}, ensure_ascii=False)

    async def complete(
        self, messages: list[Message], temperature: float, max_tokens: int
    ) -> LLMResult:
        self.calls.append(
            {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        )
        if self.delay:
            await asyncio.sleep(self.delay)
        text = self._queue.popleft() if self._queue else self._canned(messages)
        prompt_chars = sum(len(message["content"]) for message in messages)
        return LLMResult(
            text=text,
            prompt_tokens=max(1, prompt_chars // 4),
            completion_tokens=max(1, len(text) // 4),
            model=self.model,
        )


# --------------------------------------------------------------------------- #
# Sélection par la configuration
# --------------------------------------------------------------------------- #
@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    if provider == "fake":
        return FakeProvider()
    if provider == "anthropic":
        if not settings.llm_api_key:
            raise AIConfigurationError(
                "Le fournisseur IA n'est pas configuré : renseignez LLM_API_KEY dans .env, "
                "puis redémarrez le service api."
            )
        return AnthropicProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            effort=settings.llm_effort,
            timeout=settings.llm_timeout_seconds,
        )
    raise AIConfigurationError(
        f"Fournisseur IA inconnu : « {settings.llm_provider} ». Valeurs possibles pour "
        "LLM_PROVIDER : anthropic, fake."
    )
