"""Erreurs de la couche IA. Chacune porte un message en français affichable tel quel
et le code HTTP que l'API renvoie (voir le gestionnaire dans app/main.py)."""


class AIError(Exception):
    status_code = 502

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AIConfigurationError(AIError):
    """Clé d'API manquante ou refusée, modèle introuvable."""

    status_code = 503


class LLMProviderError(AIError):
    """Le fournisseur a échoué (réseau, quota, erreur serveur, refus)."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class AIQuotaError(LLMProviderError):
    """Quota dépassé : celui de la clé Gemini, ou la limite d'usage de l'utilisateur."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message, status_code=429)
        # Délai annoncé par le fournisseur avant un nouvel essai (limite par minute).
        self.retry_after = retry_after


class AIEmptyResponseError(LLMProviderError):
    """Le modèle a répondu sans aucun texte."""


class AIOutputError(AIError):
    """La réponse du modèle reste inexploitable après la tentative de réparation."""


class AITimeoutError(AIError):
    status_code = 504
