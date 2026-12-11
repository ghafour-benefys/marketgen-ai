"""Chargement de platform_rules.yaml et contrôle des longueurs."""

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

    def char_limits(self) -> dict[str, int]:
        """Champ -> longueur maximale en caractères."""
        limits = {"hook": self.hook_max_chars, "body": self.body_max_chars}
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


def length_violations(texts: Any, rules: PlatformRules) -> list[LengthViolation]:
    """Champs de `texts` (objet avec hook, body, email_subject…) qui dépassent leur limite."""
    violations = []
    for field, limit in rules.char_limits().items():
        value = getattr(texts, field, None) or ""
        if len(value) > limit:
            violations.append(LengthViolation(field=field, length=len(value), limit=limit))
    return violations
