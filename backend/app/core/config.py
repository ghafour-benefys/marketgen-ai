"""Configuration de l'application, lue depuis les variables d'environnement."""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MarketGen AI"
    api_prefix: str = "/api/v1"

    # Obligatoires : aucune valeur par défaut, aucun secret dans le code.
    database_url: str
    jwt_secret: str

    # "production" interdit les réglages de développement (codes d'e-mail dans les logs).
    environment: str = "development"
    enable_docs: bool = False  # /docs et /openapi.json, à n'activer qu'en développement

    # Comptes : vérification de l'adresse e-mail, limite d'inscriptions par adresse IP
    # sur 24 heures (0 = illimité).
    email_verification_required: bool = True
    email_code_ttl_minutes: int = 30
    email_code_max_attempts: int = 5
    email_code_resend_seconds: int = 60
    # Codes envoyés par compte et par usage sur 24 heures : borne les essais possibles.
    email_code_daily_limit: int = 5
    signup_limit_per_ip: int = 3
    # Connexion : échecs tolérés sur LOGIN_WINDOW_MINUTES pour un même couple
    # (adresse e-mail, adresse IP), puis pour une même adresse IP (0 = illimité).
    login_max_attempts: int = 5
    login_max_attempts_per_ip: int = 20
    login_window_minutes: int = 15

    # Envoi d'e-mails (codes de vérification et de réinitialisation). Sans SMTP_HOST, le
    # message est écrit dans les logs du serveur : en développement uniquement.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True

    @model_validator(mode="after")
    def _production_needs_a_strong_secret(self) -> "Settings":
        if self.environment.strip().lower() == "production" and (
            len(self.jwt_secret) < 32 or "change-me" in self.jwt_secret
        ):
            raise ValueError(
                "JWT_SECRET doit être une valeur aléatoire d'au moins 32 caractères en production."
            )
        return self

    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Couche IA : Google Gemini. La clé n'a pas de valeur par défaut et ne quitte pas le serveur.
    gemini_api_key: str | None = None
    # Modèle généraliste recommandé par Google (https://aistudio.google.com/docs/latest-model).
    gemini_model: str = "gemini-3.8-flash"
    # Modèle Gemini de repli quand le principal est saturé, hors quota ou trop lent.
    gemini_fallback_model: str | None = "gemini-3.5-flash-lite"
    gemini_thinking_level: str = "low"  # low | medium | high | xhigh
    # Fournisseurs de secours compatibles OpenAI, essayés après Gemini. Sans clé ou sans
    # modèle, le fournisseur est simplement ignoré.
    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_max_output_tokens: int = 4000  # l'offre gratuite limite à 8 000 jetons par minute
    groq_json_mode: str = "json_object"
    groq_reasoning_effort: str | None = "low"
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = ""  # identifiant d'un modèle « :free », à choisir sur openrouter.ai
    openrouter_max_output_tokens: int = 4000
    openrouter_json_mode: str = "json_schema"
    # Délai d'une tentative sur un fournisseur, puis délai total d'une opération IA
    # (plusieurs tentatives possibles le long de la chaîne de secours).
    # Ordre de la chaîne de secours : le plus fiable en premier, OpenRouter en dernier.
    # Un fournisseur absent de la liste est essayé après ceux qui y figurent.
    # Visuels de post : fond d'ambiance par Cloudflare Workers AI (facultatif). Sans ces
    # deux valeurs, le visuel utilise un dégradé aux couleurs de la marque.
    cloudflare_account_id: str | None = None
    cloudflare_api_token: str | None = None
    cloudflare_image_model: str = "@cf/black-forest-labs/flux-1-schnell"
    cloudflare_image_steps: int = 4
    image_timeout_seconds: float = 40.0

    # Publication directe sur Facebook / Instagram : application Meta (facultatif).
    meta_app_id: str | None = None
    meta_app_secret: str | None = None
    # Adresse de retour après la connexion Facebook, déclarée dans l'application Meta
    # (page « Réseaux » de l'interface, ex. http://localhost:8501/Reseaux).
    meta_redirect_uri: str | None = None
    meta_graph_version: str = "v26.0"
    # « Facebook Login for Business » : identifiant de la configuration de connexion créée
    # dans l'application Meta. Renseigné, il remplace la liste des autorisations demandées.
    meta_login_config_id: str | None = None
    # Connexion directe avec Instagram (sans Page Facebook) : identifiant et secret de la
    # rubrique « Instagram » de l'application Meta, différents de ceux de Facebook Login.
    instagram_app_id: str | None = None
    instagram_app_secret: str | None = None
    instagram_redirect_uri: str | None = None
    # Adresse publique de cette API (ex. https://api.exemple.com) : Instagram y télécharge
    # l'image à publier. Vide : publication Instagram désactivée.
    public_api_url: str | None = None
    # Origine HTTPS du relais de développement. Ne remplace pas les URL de production.
    social_public_url: str | None = None

    # Fuseau horaire des dates affichées dans les exports (nom IANA).
    app_timezone: str = "Africa/Casablanca"

    llm_provider_order: str = "groq,gemini,openrouter"
    llm_attempt_timeout_seconds: float = 40.0
    llm_timeout_seconds: float = 120.0
    # Durée pendant laquelle un fournisseur qui vient d'échouer est mis de côté.
    llm_provider_cooldown_seconds: float = 120.0
    # Limite d'usage : appels au modèle par utilisateur sur 24 heures glissantes (0 = illimité).
    ai_daily_call_limit: int = 100
    # Plafond de dépense global : coût estimé de tous les appels sur 24 heures glissantes,
    # en dollars (0 = illimité). Au-delà, plus aucun appel au modèle n'est lancé.
    ai_daily_budget_usd: float = 2.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
