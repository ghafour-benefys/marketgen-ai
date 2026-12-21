"""Garde-fous de dépense, vérifiés à l'entrée des routes qui sollicitent le modèle
(jamais au milieu d'une génération) :

1. l'adresse e-mail du compte doit être vérifiée ;
2. plafond global : coût estimé de tous les appels sur 24 heures glissantes
   (AI_DAILY_BUDGET_USD) ;
3. limite par utilisateur : nombre d'appels sur 24 heures glissantes
   (AI_DAILY_CALL_LIMIT).

Chaque appel au modèle est journalisé dans `llm_calls`, avec son coût estimé.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, status
from sqlalchemy import func, select

from app.ai.errors import AIQuotaError
from app.core.config import get_settings
from app.core.database import DbSession
from app.core.planned_models import LlmCall
from app.modules.auth.service import CurrentUser

logger = logging.getLogger(__name__)

WINDOW = timedelta(hours=24)


async def enforce_ai_quota(user: CurrentUser, db: DbSession) -> None:
    settings = get_settings()
    if settings.email_verification_required and not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vérifiez votre adresse e-mail avant d'utiliser l'IA.",
        )

    await check_ai_budget(db, user.id)


async def check_ai_budget(db: DbSession, user_id: uuid.UUID, calls: int = 1) -> None:
    """Vérifie aussi le budget disponible avant une analyse facultative par lot."""
    settings = get_settings()
    since = datetime.now(UTC) - WINDOW
    budget = settings.ai_daily_budget_usd
    if budget > 0:
        spent = (
            await db.execute(
                select(func.coalesce(func.sum(LlmCall.cost), 0)).where(LlmCall.created_at >= since)
            )
        ).scalar_one()
        if float(spent) >= budget:
            logger.error(
                "Plafond de dépense IA atteint : %.4f $ sur 24 h (plafond %.2f $).", spent, budget
            )
            raise AIQuotaError(
                "Le service a atteint son plafond d'utilisation de l'IA pour aujourd'hui. "
                "Réessayez demain."
            )

    limit = settings.ai_daily_call_limit
    if limit > 0:
        used = (
            await db.execute(
                select(func.count())
                .select_from(LlmCall)
                .where(LlmCall.user_id == user_id, LlmCall.created_at >= since)
            )
        ).scalar_one()
        if used + calls > limit:
            raise AIQuotaError(
                f"Vous avez atteint la limite de {limit} appels à l'IA sur 24 heures. "
                "Réessayez plus tard."
            )


AIQuota = Depends(enforce_ai_quota)
