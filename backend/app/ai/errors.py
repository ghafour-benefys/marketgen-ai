"""Erreurs de la couche IA. Chacune porte un message en français affichable tel quel
et le code HTTP que l'API renvoie (voir le gestionnaire dans app/main.py)."""


class AIError(Exception):
    status_code = 502

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AIConfigurationError(AIError):
    """Fournisseur absent, inconnu ou clé d'API manquante / refusée."""

    status_code = 503


class LLMProviderError(AIError):
    """Le fournisseur a échoué (réseau, quota, erreur serveur, refus)."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class AIOutputError(AIError):
    """La réponse du modèle reste inexploitable après la tentative de réparation."""


class AITimeoutError(AIError):
    status_code = 504
