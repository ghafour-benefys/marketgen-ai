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

    # Couche IA. LLM_PROVIDER : "anthropic" (réel) ou "fake" (réponses fixes : tests, démo).
    llm_provider: str = "anthropic"
    llm_api_key: str | None = None
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "low"
    llm_timeout_seconds: float = 60.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
