"""Double de test du fournisseur LLM : aucun appel réseau, aucun coût.

Il vit dans `tests/` et n'est jamais importé par l'application, qui ne connaît
que Gemini. Les tests l'injectent à la place de `get_llm_provider`.
"""

import asyncio
import json
import re
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from app.ai.providers import LLMProvider, LLMResult, Message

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
    elif platform == "pinterest":
        variant["pin_title"] = f"{prefix} — {sample['cta']}"[:100]
        variant["keywords"] = [f"mot clé {index}" for index in range(1, 7)]
    else:
        count = {"instagram": 16, "facebook": 2, "linkedin": 4, "tiktok": 4, "x": 2}.get(
            platform, 3
        )
        variant["hashtags"] = [f"demo{index}" for index in range(1, count + 1)]
    if platform == "x":  # la publication entière doit tenir dans 280 caractères
        variant["hook"] = variant["hook"][:60]
        variant["body"] = sample["body"][:120]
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
        self,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResult:
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "json_schema": json_schema,
            }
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
            provider=self.name,
        )
