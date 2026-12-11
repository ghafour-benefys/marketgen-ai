"""Limite d'usage de l'IA par utilisateur, pour maîtriser la facture Gemini.

Chaque appel au modèle est journalisé dans `llm_calls` : on compte ceux de
l'utilisateur sur 24 heures glissantes et on refuse (HTTP 429) au-delà de
AI_DAILY_CALL_LIMIT. Le contrôle a lieu à l'entrée des routes qui sollicitent
le modèle, jamais au milieu d'une génération.
"""

from datetime import UTC, datetime, timedelta

from fastapi import Depends
from sqlalchemy import func, select

from app.ai.errors import AIQuotaError
from app.core.config import get_settings
from app.core.database import DbSession
from app.core.planned_models import LlmCall
from app.modules.auth.service import CurrentUser

WINDOW = timedelta(hours=24)


async def enforce_ai_quota(user: CurrentUser, db: DbSession) -> None:
    limit = get_settings().ai_daily_call_limit
    if limit <= 0:
        return
    since = datetime.now(UTC) - WINDOW
    used = (
        await db.execute(
            select(func.count())
            .select_from(LlmCall)
            .where(LlmCall.user_id == user.id, LlmCall.created_at >= since)
        )
    ).scalar_one()
    if used >= limit:
        raise AIQuotaError(
            f"Vous avez atteint la limite de {limit} appels à l'IA sur 24 heures. "
            "Réessayez plus tard."
        )


AIQuota = Depends(enforce_ai_quota)
