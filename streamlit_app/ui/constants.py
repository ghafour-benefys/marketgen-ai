"""Libellés français des valeurs métier renvoyées par l'API."""

# valeur -> (libellé, icône Bootstrap, description)
TONES: dict[str, tuple[str, str, str]] = {
    "professionnel": ("Professionnel", "briefcase", "Crédible, clair et expert."),
    "emotionnel": ("Émotionnel", "heart", "Chaleureux, proche, qui raconte une histoire."),
    "humoristique": ("Humoristique", "emoji-laughing", "Léger, complice et décalé."),
    "commercial": ("Commercial", "megaphone", "Direct, orienté offre et passage à l'action."),
}

OBJECTIVES: dict[str, str] = {
    "notoriete": "Notoriété",
    "engagement": "Engagement",
    "conversion": "Conversion",
    "fidelisation": "Fidélisation",
}

LANGUAGES: dict[str, str] = {
    "fr": "Français",
    "ar": "Arabe",
    "darija": "Darija",
    "en": "Anglais",
}

# Langues d'interface qui s'écrivent de droite à gauche.
RTL_LANGUAGES = {"ar", "darija"}

SECTORS: list[str] = [
    "Alimentation & Restauration",
    "Mode & Beauté",
    "Technologie",
    "Santé & Bien-être",
    "Éducation & Formation",
    "Tourisme & Hôtellerie",
    "Immobilier",
    "Finance & Assurance",
    "Commerce & Distribution",
    "Services aux entreprises",
    "Autre",
]

DEFAULT_COLORS = {"primary": "#6366F1", "secondary": "#8B5CF6", "accent": "#EC4899"}


def tone_label(value: str) -> str:
    return TONES.get(value, (value,))[0]


def split_words(text: str) -> list[str]:
    """« a, b ; c » ou une entrée par ligne -> ['a', 'b', 'c'] sans doublon."""
    words: dict[str, None] = {}
    for chunk in text.replace(";", ",").replace("\n", ",").split(","):
        chunk = chunk.strip()
        if chunk:
            words.setdefault(chunk)
    return list(words)


# valeur -> (libellé, icône Bootstrap)
PLATFORMS: dict[str, tuple[str, str]] = {
    "instagram": ("Instagram", "instagram"),
    "facebook": ("Facebook", "facebook"),
    "pinterest": ("Pinterest", "pinterest"),
    "tiktok": ("TikTok", "tiktok"),
    "linkedin": ("LinkedIn", "linkedin"),
    "x": ("X", "twitter-x"),
    "email": ("E-mail", "envelope"),
}

# Ton d'une génération : valeur -> libellé.
BRIEF_TONES: dict[str, str] = {
    "professionnel": "Professionnel",
    "amical": "Amical",
    "fun": "Fun",
    "vendeur": "Vendeur",
}
# Ton proposé par défaut dans le Studio, d'après le ton de la marque.
BRAND_TONE_TO_BRIEF_TONE = {
    "professionnel": "professionnel",
    "emotionnel": "amical",
    "humoristique": "fun",
    "commercial": "vendeur",
}

# valeur -> (libellé, couleur de badge)
VARIANTS: dict[str, tuple[str, str]] = {
    "emotional": ("Émotionnelle", "rose"),
    "informative": ("Informative", "indigo"),
    "promotional": ("Promotionnelle", "orange"),
}

CONTENT_TYPES: dict[str, str] = {
    "post_social": "Publication sociale",
    "product_description": "Description de produit",
    "slogan": "Slogan",
    "sponsored_ad": "Publicité sponsorisée",
    "video_script": "Script vidéo",
    "promo_email": "E-mail promotionnel",
    "linkedin_post": "Publication LinkedIn",
    "cta": "Appel à l'action",
}

# Objectifs tels qu'on les formule dans un brief.
BRIEF_OBJECTIVES: dict[str, str] = {
    "conversion": "Augmenter les conversions",
    "notoriete": "Développer la notoriété",
    "engagement": "Stimuler l'engagement",
    "fidelisation": "Fidéliser les clients",
}

SOURCES: dict[str, str] = {
    "generated": "Générée par l'IA",
    "manual": "Modifiée à la main",
    "optimized": "Optimisée avec l’IA",
}


def platform_label(value: str) -> str:
    return PLATFORMS.get(value, (value,))[0]


def parse_brand_brief(brand: dict) -> dict | None:
    """Brand Brief de la marque (JSON stocké dans brand_brief), ou None s'il n'existe pas."""
    import json

    try:
        brief = json.loads(brand.get("brand_brief") or "")
    except ValueError:
        return None
    required = {"style_summary", "tone_guidelines", "content_strategies"}
    return brief if isinstance(brief, dict) and required <= set(brief) else None


# Calendrier éditorial : statut -> (libellé, couleur de badge)
CALENDAR_STATUSES: dict[str, tuple[str, str]] = {
    "draft": ("Brouillon", "gris"),
    "validated": ("Validé", "indigo"),
    "scheduled": ("Planifié", "orange"),
    "published": ("Publié", "vert"),
}
# Action proposée pour passer à un statut.
CALENDAR_ACTIONS: dict[str, str] = {
    "draft": "Remettre en brouillon",
    "validated": "Valider",
    "scheduled": "Planifier",
    "published": "Marquer comme publié",
}
PILLARS: dict[str, str] = {
    "promo": "Promotion",
    "educational": "Pédagogie",
    "engaging": "Engagement",
}
