"""Configuration de l'application, lue depuis les variables d'environnement."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MarketGen AI"
    api_prefix: str = "/api/v1"

    # Obligatoires : aucune valeur par défaut, aucun secret dans le code.
    database_url: str
    jwt_secret: str

    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Couche IA : Google Gemini. La clé n'a pas de valeur par défaut et ne quitte pas le serveur.
    gemini_api_key: str | None = None
    # Modèle généraliste recommandé par Google (https://aistudio.google.com/docs/latest-model).
    gemini_model: str = "gemini-4-hydrogen"
    gemini_thinking_level: str = "low"  # low | medium | high | xhigh
    llm_timeout_seconds: float = 60.0
    # Limite d'usage : appels au modèle par utilisateur sur 24 heures glissantes (0 = illimité).
    ai_daily_call_limit: int = 100


@lru_cache
def get_settings() -> Settings:
    return Settings()
