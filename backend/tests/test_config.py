"""Réglages refusés en production."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

BASE = {"database_url": "postgresql+asyncpg://u:p@db:5432/x", "_env_file": None}


def test_production_refuses_a_weak_jwt_secret():
    for weak in ("change-me", "court", "change-me-" + "x" * 40):
        with pytest.raises(ValidationError, match="JWT_SECRET"):
            Settings(environment="production", jwt_secret=weak, **BASE)


def test_production_accepts_a_strong_jwt_secret_and_development_stays_permissive():
    assert Settings(environment="production", jwt_secret="a" * 64, **BASE).jwt_secret
    assert Settings(environment="development", jwt_secret="change-me", **BASE).jwt_secret
