"""Passerelle IA : point d'entrée unique des modules vers le modèle de langage.

`AIGateway.run()` rend le prompt (Jinja2), appelle Gemini en lui demandant
une sortie JSON conforme au schéma, extrait et valide le JSON (Pydantic), tente UNE
réparation si la sortie est invalide, et journalise chaque appel dans llm_calls.
"""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import Awaitable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Generic, TypeVar

from fastapi import Depends
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.errors import AIOutputError, AITimeoutError
from app.ai.providers import LLMProvider, Message, estimate_cost, get_llm_provider
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.planned_models import LlmCall

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).parent / "prompts"
# Dans un gabarit, ce qui précède ce séparateur est le message système (consignes),
# ce qui suit est le message utilisateur (données).
USER_SEPARATOR = "---USER---"

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class TaskSettings:
    temperature: float
    # Large : sur les modèles à réflexion adaptative, la réflexion compte dans ce plafond.
    max_tokens: int = 16000


TASKS: dict[str, TaskSettings] = {
    "brand_brief": TaskSettings(temperature=0.3),  # analyse : stable
    "generate_post": TaskSettings(temperature=0.8),  # création : varié
    "shorten_post": TaskSettings(temperature=0.3),
    "keywords_hashtags": TaskSettings(temperature=0.3),  # analyse : stable
    "analyze": TaskSettings(temperature=0.2, max_tokens=4096),
    "optimize": TaskSettings(temperature=0.4),
}
REPAIR_TEMPERATURE = 0.0


@dataclass(frozen=True)
class GatewayResult(Generic[T]):
    output: T
    llm_call_id: uuid.UUID | None  # dernier appel journalisé (None sans journal)
    repaired: bool  # True si la première réponse était invalide


class _InvalidOutput(Exception):
    """Sortie du modèle impossible à lire ou non conforme au schéma."""


# --------------------------------------------------------------------------- #
# Rendu des prompts
# --------------------------------------------------------------------------- #
def neutralize(value: Any) -> str:
    """Empêche un texte saisi par l'utilisateur de fermer la balise
    <donnees_utilisateur> ou d'en imiter d'autres : les chevrons sont remplacés."""
    return str(value if value is not None else "").replace("<", "‹").replace(">", "›")


def _to_json(value: Any) -> str:
    return neutralize(json.dumps(value, ensure_ascii=False, indent=2, default=str))


_environment = Environment(
    loader=FileSystemLoader(PROMPTS_DIR),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
    autoescape=False,
    keep_trailing_newline=False,
)
_environment.filters["ud"] = neutralize  # « user data »
_environment.filters["ud_json"] = _to_json


def render_prompt(template: str, context: dict[str, Any]) -> list[Message]:
    rendered = _environment.get_template(template).render(**context)
    system, separator, user = rendered.partition(USER_SEPARATOR)
    if not separator:
        return [{"role": "user", "content": rendered.strip()}]
    return [
        {"role": "system", "content": system.strip()},
        {"role": "user", "content": user.strip()},
    ]


# --------------------------------------------------------------------------- #
# Lecture de la sortie
# --------------------------------------------------------------------------- #
def extract_json(text: str) -> Any:
    """Premier objet ou tableau JSON trouvé dans le texte (tolère les balises de code
    et le texte autour)."""
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character not in "{[":
            continue
        try:
            value, _ = decoder.raw_decode(text, index)
        except json.JSONDecodeError:
            continue
        return value
    raise _InvalidOutput("aucun JSON valide dans la réponse")


def _parse(text: str, schema: type[T], validation_context: dict[str, Any] | None) -> T:
    data = extract_json(text)
    try:
        return schema.model_validate(data, context=validation_context)
    except ValidationError as error:
        problems = [
            f"{'.'.join(str(part) for part in item['loc']) or 'racine'} : {item['msg']}"
            for item in error.errors()[:8]
        ]
        raise _InvalidOutput("; ".join(problems)) from error


def _repair_request(problem: str, schema: type[BaseModel]) -> str:
    return (
        "Ta réponse précédente est inexploitable : "
        f"{problem}.\n"
        "Renvoie uniquement un objet JSON valide et complet, sans texte autour ni balises "
        "de code, conforme à ce schéma JSON :\n"
        f"{json.dumps(schema.model_json_schema(), ensure_ascii=False)}"
    )


# --------------------------------------------------------------------------- #
# Passerelle
# --------------------------------------------------------------------------- #
class AIGateway:
    def __init__(
        self,
        provider: LLMProvider,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self.provider = provider
        # Le journal s'écrit dans des sessions courtes et indépendantes : plusieurs
        # appels peuvent tourner en parallèle, et la trace survit à un échec de la requête.
        self._session_factory = session_factory

    async def run(
        self,
        task: str,
        template: str,
        context: dict[str, Any],
        output_schema: type[T],
        user_id: uuid.UUID | None,
        *,
        validation_context: dict[str, Any] | None = None,
    ) -> GatewayResult[T]:
        settings = TASKS[task]
        messages = render_prompt(template, context)

        json_schema = output_schema.model_json_schema()

        result, call_id = await self._call(
            task, messages, settings.temperature, settings.max_tokens, user_id, json_schema
        )
        try:
            output = _parse(result.text, output_schema, validation_context)
            return GatewayResult(output=output, llm_call_id=call_id, repaired=False)
        except _InvalidOutput as first_problem:
            logger.warning("Sortie invalide pour %s (%s) : réparation", task, first_problem)
            repair_messages = [
                *messages,
                {"role": "assistant", "content": result.text.strip() or "(réponse vide)"},
                {"role": "user", "content": _repair_request(str(first_problem), output_schema)},
            ]

        result, call_id = await self._call(
            f"{task}.repair",
            repair_messages,
            REPAIR_TEMPERATURE,
            settings.max_tokens,
            user_id,
            json_schema,
        )
        try:
            output = _parse(result.text, output_schema, validation_context)
        except _InvalidOutput as second_problem:
            raise AIOutputError(
                "Le modèle a renvoyé une réponse inexploitable, même après une tentative de "
                f"correction ({second_problem}). Réessayez."
            ) from second_problem
        return GatewayResult(output=output, llm_call_id=call_id, repaired=True)

    async def _call(
        self,
        task: str,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        user_id: uuid.UUID | None,
        json_schema: dict[str, Any] | None = None,
    ):
        started = time.perf_counter()
        result = await self.provider.complete(messages, temperature, max_tokens, json_schema)
        latency_ms = round((time.perf_counter() - started) * 1000)
        call_id = await self._log(task, result, latency_ms, user_id)
        return result, call_id

    async def _log(self, task, result, latency_ms: int, user_id) -> uuid.UUID | None:
        if self._session_factory is None:
            return None
        call = LlmCall(
            user_id=user_id,
            task=task,
            provider=result.provider or self.provider.name,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            latency_ms=latency_ms,
            cost=estimate_cost(result.model, result.prompt_tokens, result.completion_tokens),
        )
        try:
            async with self._session_factory() as session:
                session.add(call)
                await session.commit()
        except Exception:  # le journal ne doit jamais faire échouer une génération
            logger.exception("Journalisation de l'appel LLM impossible (%s)", task)
            return None
        return call.id


async def run_with_timeout(operation: Awaitable[T]) -> T:
    """Borne une opération IA (un ou plusieurs appels) au délai total configuré."""
    timeout = get_settings().llm_timeout_seconds
    try:
        return await asyncio.wait_for(operation, timeout=timeout)
    except TimeoutError as error:
        raise AITimeoutError(
            f"L'IA n'a pas répondu en {timeout:.0f} secondes. Réessayez, ou réduisez le nombre "
            "de plateformes."
        ) from error


def get_ai_gateway(
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> AIGateway:
    return AIGateway(provider, session_factory)


Gateway = Annotated[AIGateway, Depends(get_ai_gateway)]
