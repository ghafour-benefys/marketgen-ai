"""Énumérations métier partagées entre les modules.

Les noms des membres sont identiques à leurs valeurs : ce sont eux que SQLAlchemy
écrit dans les types ENUM PostgreSQL.
"""

from enum import StrEnum


class Tone(StrEnum):
    professionnel = "professionnel"
    emotionnel = "emotionnel"
    humoristique = "humoristique"
    commercial = "commercial"


class Objective(StrEnum):
    notoriete = "notoriete"
    engagement = "engagement"
    conversion = "conversion"
    fidelisation = "fidelisation"


class Language(StrEnum):
    fr = "fr"
    ar = "ar"
    darija = "darija"
    en = "en"


class CalendarStatus(StrEnum):
    draft = "draft"
    validated = "validated"
    scheduled = "scheduled"
    published = "published"
