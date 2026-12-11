"""Chargement de platform_rules.yaml et contrôle des longueurs."""

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

RULES_PATH = Path(__file__).parent / "platform_rules.yaml"

FIELD_LABELS = {
    "hook": "l'accroche",
    "body": "le corps",
    "email_subject": "l'objet",
    "email_preview": "le texte d'aperçu",
    "pin_title": "le titre d'épingle",
    "post": "la publication entière",
}


class Range(BaseModel):
    min: int = 0
    max: int


class PlatformRules(BaseModel):
    label: str
    hook_max_chars: int
    body_target_chars: int
    body_max_chars: int
    emojis: Range
    hashtags: Range
    cta_required: bool = True
    structure: str
    tone: str
    email_subject_max_chars: int | None = None
    email_preview_max_chars: int | None = None
    script_scenes: Range | None = None
    keywords: Range | None = None
    pin_title_max_chars: int | None = None
    post_max_chars: int | None = None

    def char_limits(self) -> dict[str, int]:
        """Champ -> longueur maximale en caractères."""
        limits = {"hook": self.hook_max_chars, "body": self.body_max_chars}
        if self.pin_title_max_chars:
            limits["pin_title"] = self.pin_title_max_chars
        if self.email_subject_max_chars:
            limits["email_subject"] = self.email_subject_max_chars
        if self.email_preview_max_chars:
            limits["email_preview"] = self.email_preview_max_chars
        return limits


@dataclass(frozen=True)
class LengthViolation:
    field: str
    length: int
    limit: int

    def describe(self) -> str:
        label = FIELD_LABELS.get(self.field, self.field)
        return f"{label} fait {self.length} caractères (maximum {self.limit})"


@lru_cache
def load_platform_rules() -> dict[str, PlatformRules]:
    raw = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))
    return {name: PlatformRules.model_validate(rules) for name, rules in raw.items()}


def get_rules(platform: str) -> PlatformRules:
    return load_platform_rules()[platform]


def assembled_post(texts: Any) -> str:
    """Publication telle qu'elle est copiée : accroche, corps, appel à l'action, hashtags."""
    hashtags = " ".join(f"#{tag}" for tag in getattr(texts, "hashtags", None) or [])
    parts = [getattr(texts, "hook", ""), getattr(texts, "body", ""), getattr(texts, "cta", "")]
    return "\n\n".join(part for part in [*parts, hashtags] if part)


def char_count(texts: Any, rules: PlatformRules) -> tuple[int, int, str]:
    """(longueur, limite, portée) du compteur affiché sous une variante.

    Portée « post » quand le réseau limite la publication entière (X), sinon « body »."""
    if rules.post_max_chars:
        return len(assembled_post(texts)), rules.post_max_chars, "post"
    return len(getattr(texts, "body", "") or ""), rules.body_max_chars, "body"


def length_violations(texts: Any, rules: PlatformRules) -> list[LengthViolation]:
    """Champs de `texts` (objet avec hook, body, email_subject…) qui dépassent leur limite."""
    violations = []
    for field, limit in rules.char_limits().items():
        value = getattr(texts, field, None) or ""
        if len(value) > limit:
            violations.append(LengthViolation(field=field, length=len(value), limit=limit))
    if rules.post_max_chars:
        length = len(assembled_post(texts))
        if length > rules.post_max_chars:
            violations.append(
                LengthViolation(field="post", length=length, limit=rules.post_max_chars)
            )
    return violations


# --------------------------------------------------------------------------- #
# Mots mélangeant deux alphabets
# --------------------------------------------------------------------------- #
_SCRIPTS = ("ARABIC", "LATIN", "CYRILLIC")
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)  # suites de lettres (les chiffres séparent)
TEXT_FIELDS = ("hook", "body", "cta", "email_subject", "email_preview", "pin_title")


def _script(character: str) -> str | None:
    name = unicodedata.name(character, "")
    return next((script for script in _SCRIPTS if name.startswith(script)), None)


def mixed_script_words(text: str | None) -> list[str]:
    """Mots dont les lettres viennent de deux alphabets, comme « بريتuel » (arabe + latin)
    ou « Jоd » (latin + cyrillique). Un nom en alphabet latin isolé dans un texte arabe
    n'est pas concerné : seul le mélange à l'intérieur d'un même mot est une erreur."""
    found: dict[str, None] = {}
    for word in _WORD.findall(text or ""):
        scripts = {script for script in map(_script, word) if script}
        if len(scripts) > 1:
            found.setdefault(word)
    return list(found)


def script_problems(texts: Any) -> list[str]:
    """Mots fautifs dans tous les champs de texte d'une variante (scènes et mots-clés inclus)."""
    values = [getattr(texts, field, None) for field in TEXT_FIELDS]
    values += list(getattr(texts, "video_script", None) or [])
    values += list(getattr(texts, "keywords", None) or [])
    found: dict[str, None] = {}
    for value in values:
        for word in mixed_script_words(value):
            found.setdefault(word)
    return list(found)
