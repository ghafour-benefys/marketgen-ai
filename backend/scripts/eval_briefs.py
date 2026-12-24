"""Évaluation de la génération : rejoue 20 briefs avec Gemini (clé de .env).

    docker compose exec api python -m scripts.eval_briefs

Une marque de cosmétiques fictive, des objectifs, plateformes, langues et types de
contenu variés. Le script passe par le même code que l'API (passerelle, gabarits,
validation, réparation, raccourcissement) mais n'écrit rien en base.

Il affiche le taux de JSON valides et les dépassements de longueur, et se termine
avec un code de sortie non nul si un brief n'a pas produit de JSON valide.

Attention : ce script consomme des jetons Gemini, facturés sur l'offre payante
(21 appels au minimum : 1 analyse de marque + 20 générations de 3 variantes).
"""

import argparse
import asyncio
import sys
import time
from dataclasses import dataclass

from app.ai.errors import AIError
from app.ai.gateway import AIGateway
from app.ai.providers import LLMProvider, estimate_cost, get_llm_provider
from app.modules.brands.schemas import BrandBrief
from app.modules.content.schemas import VARIANT_TYPES
from app.modules.content.service import PlatformGeneration, build_context, generate_for_platform

BRAND = {
    "name": "Éclat Atlas",
    "sector": "Mode & Beauté",
    "description": (
        "Marque marocaine de cosmétiques naturels à l'huile d'argan et à la figue de "
        "barbarie, fabriqués à Agadir en petites séries, vendus en ligne et en parapharmacie."
    ),
    "tone": "emotionnel",
    "languages": ["fr", "ar", "darija", "en"],
    "objectives": ["notoriete", "engagement", "conversion", "fidelisation"],
    "words_to_use": ["naturel", "éclat", "rituel", "argan"],
    "words_to_avoid": ["miracle", "anti-âge", "chimique"],
}
AUDIENCES = [
    {
        "label": "Jeunes actives urbaines",
        "age_min": 22,
        "age_max": 35,
        "interests": ["skincare", "bien-être", "mode responsable"],
        "needs": ["routine simple", "ingrédients transparents"],
    },
    {
        "label": "Mamans pressées",
        "age_min": 30,
        "age_max": 45,
        "interests": ["famille", "bons plans"],
        "needs": ["gain de temps", "produits sûrs"],
    },
]
PRODUCTS = [
    {
        "name": "Sérum Éclat à l'huile d'argan",
        "description": "Sérum visage léger, 30 ml, pour le matin et le soir.",
        "benefits": ["Hydrate sans effet gras", "Illumine le teint", "98 % d'origine naturelle"],
        "ingredients": ["huile d'argan", "huile de figue de barbarie", "vitamine E"],
        "sales_points": ["boutique en ligne", "parapharmacies partenaires"],
        "price": "249.00",
    },
    {
        "name": "Savon noir à l'eucalyptus",
        "description": "Savon noir traditionnel pour le rituel du hammam, pot de 200 g.",
        "benefits": ["Exfolie en douceur", "Prépare la peau au gommage"],
        "ingredients": ["pâte d'olive noire", "huile essentielle d'eucalyptus"],
        "sales_points": ["boutique en ligne"],
        "price": "89.00",
    },
    {
        "name": "Huile de figue de barbarie",
        "description": "Huile pure pressée à froid, flacon de 15 ml.",
        "benefits": ["Nourrit le contour des yeux", "Riche en vitamine E"],
        "ingredients": ["huile de pépins de figue de barbarie"],
        "sales_points": ["boutique en ligne", "parapharmacies partenaires"],
        "price": "390.00",
    },
]

# (objectif, plateforme, langue, type de contenu, produit, audience, consigne)
BRIEFS: list[tuple[str, str, str, str, int | None, int | None, str | None]] = [
    ("conversion", "instagram", "fr", "post_social", 0, 0, None),
    ("conversion", "facebook", "fr", "sponsored_ad", 0, 1, "Livraison offerte dès 300 DH."),
    ("conversion", "email", "fr", "promo_email", 2, 0, "Offre valable jusqu'à dimanche."),
    ("conversion", "tiktok", "darija", "video_script", 1, 0, None),
    ("conversion", "linkedin", "en", "linkedin_post", None, None, "Angle : export et B2B."),
    ("notoriete", "instagram", "ar", "post_social", None, 0, None),
    ("notoriete", "linkedin", "fr", "linkedin_post", None, None, "Parler de l'atelier d'Agadir."),
    ("notoriete", "tiktok", "fr", "video_script", 2, 0, None),
    ("notoriete", "facebook", "darija", "post_social", 1, 1, None),
    ("notoriete", "instagram", "en", "slogan", None, 0, None),
    ("engagement", "instagram", "fr", "post_social", 1, 0, "Poser une question à la communauté."),
    ("engagement", "facebook", "fr", "post_social", None, 1, None),
    ("engagement", "tiktok", "en", "video_script", 0, 0, None),
    ("engagement", "instagram", "darija", "cta", 0, 1, None),
    ("engagement", "linkedin", "fr", "product_description", 2, None, None),
    ("fidelisation", "email", "fr", "promo_email", None, 0, "Remercier les clientes fidèles."),
    ("fidelisation", "email", "ar", "promo_email", 0, 1, None),
    ("fidelisation", "instagram", "fr", "product_description", 1, 0, None),
    ("fidelisation", "facebook", "en", "post_social", None, None, None),
    ("fidelisation", "email", "en", "promo_email", 2, 0, "Early access for loyal customers."),
]
assert len(BRIEFS) == 20


class _MeteredProvider(LLMProvider):
    """Enveloppe le fournisseur pour compter appels, jetons et coût."""

    def __init__(self, inner: LLMProvider) -> None:
        self.inner = inner
        self.name = inner.name
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cost = 0.0

    async def complete(self, messages, temperature, max_tokens, json_schema=None):
        result = await self.inner.complete(messages, temperature, max_tokens, json_schema)
        self.calls += 1
        self.prompt_tokens += result.prompt_tokens
        self.completion_tokens += result.completion_tokens
        self.cost += estimate_cost(result.model, result.prompt_tokens, result.completion_tokens)
        return result


@dataclass
class Outcome:
    index: int
    label: str
    seconds: float
    generation: PlatformGeneration | None = None
    error: str | None = None


async def _run_brief(
    gateway: AIGateway, brand_brief: dict, index: int, spec: tuple, semaphore: asyncio.Semaphore
) -> Outcome:
    objective, platform, language, content_type, product, audience, instructions = spec
    label = f"{objective:<12} {platform:<9} {language:<6} {content_type}"
    context = build_context(
        brand=BRAND,
        brand_brief=brand_brief,
        audience=AUDIENCES[audience] if audience is not None else None,
        product=PRODUCTS[product] if product is not None else None,
        objective=objective,
        content_type=content_type,
        language=language,
        instructions=instructions,
    )
    async with semaphore:
        started = time.perf_counter()
        try:
            generation = await generate_for_platform(
                gateway, context, platform, list(VARIANT_TYPES), None
            )
        except AIError as error:
            return Outcome(index, label, time.perf_counter() - started, error=error.message)
        return Outcome(index, label, time.perf_counter() - started, generation=generation)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--concurrency", type=int, default=4, help="appels simultanés (4)")
    args = parser.parse_args()

    try:
        provider = _MeteredProvider(get_llm_provider())
    except AIError as error:
        print(f"Configuration : {error.message}", file=sys.stderr)
        return 2
    model = getattr(provider.inner, "model", "?")
    print(f"Fournisseur : {provider.name} — modèle : {model}\n")

    gateway = AIGateway(provider)  # sans base : rien n'est journalisé ni enregistré
    try:
        analysis = await gateway.run(
            "brand_brief",
            "brand_brief.v1.j2",
            {"brand": BRAND, "audiences": AUDIENCES, "products": PRODUCTS},
            BrandBrief,
            None,
        )
    except AIError as error:
        print(f"Analyse de la marque impossible : {error.message}", file=sys.stderr)
        return 1
    note = " (après réparation)" if analysis.repaired else ""
    print(f"Brand Brief : JSON valide{note}\n")

    semaphore = asyncio.Semaphore(args.concurrency)
    outcomes = await asyncio.gather(
        *(
            _run_brief(gateway, analysis.output.model_dump(), index, spec, semaphore)
            for index, spec in enumerate(BRIEFS, start=1)
        )
    )

    for outcome in outcomes:
        generation = outcome.generation
        if generation is None:
            status = f"ÉCHEC — {outcome.error}"
        else:
            notes = []
            if generation.repaired:
                notes.append("JSON réparé")
            if generation.shortened:
                notes.append(f"raccourci ({len(generation.overflow_before)} dépassement(s))")
            if generation.overflow_after:
                notes.append(f"{len(generation.overflow_after)} dépassement(s) restant(s)")
            status = "OK" + (f" — {', '.join(notes)}" if notes else "")
        print(f"{outcome.index:>2}. {outcome.label:<52} {outcome.seconds:5.1f} s  {status}")

    done = [outcome.generation for outcome in outcomes if outcome.generation]
    total = len(outcomes)
    valid_first_try = sum(1 for generation in done if not generation.repaired)
    over_before = sum(len(generation.overflow_before) for generation in done)
    over_after = sum(len(generation.overflow_after) for generation in done)
    texts = sum(len(generation.variants) for generation in done)
    slowest = max(outcome.seconds for outcome in outcomes)

    print("\n— Résultats —")
    print(f"JSON valides                 : {len(done)}/{total} ({len(done) / total:.0%})")
    print(f"  dont au premier essai      : {valid_first_try}/{total}")
    print(f"Variantes produites          : {texts}/{total * len(VARIANT_TYPES)}")
    print(
        f"Dépassements de longueur     : {over_before} avant raccourcissement, {over_after} après"
    )
    print(f"Brief le plus lent           : {slowest:.1f} s (délai de l'API : 60 s)")
    print(
        f"Appels au modèle             : {provider.calls} "
        f"({provider.prompt_tokens} jetons en entrée, {provider.completion_tokens} en sortie, "
        f"≈ {provider.cost:.2f} $)"
    )
    for outcome in outcomes:
        for problem in outcome.generation.overflow_after if outcome.generation else []:
            print(f"  brief {outcome.index} : {problem.describe()}")
    return 0 if len(done) == total else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
