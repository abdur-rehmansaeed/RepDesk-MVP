"""The switch for the superadmin's authenticator code."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def load(monkeypatch, app_env, mfa=None):
    monkeypatch.delenv("SUPERADMIN_MFA", raising=False)
    if mfa is not None:
        monkeypatch.setenv("SUPERADMIN_MFA", mfa)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "do-not-show")
    return Settings(
        _env_file=None,
        app_name="RepDesk",
        app_version="1",
        app_env=app_env,
        app_timezone="Asia/Karachi",
        api_port=8000,
        cors_origins="",
    )


@pytest.mark.parametrize("app_env", ["development", "staging", "production"])
def test_the_step_is_on_when_missing_or_true(monkeypatch, app_env):
    assert load(monkeypatch, app_env).superadmin_mfa
    assert load(monkeypatch, app_env, "true").superadmin_mfa


def test_the_step_can_be_off_in_development(monkeypatch):
    assert not load(monkeypatch, "development", "false").superadmin_mfa


@pytest.mark.parametrize("app_env", ["staging", "production", ""])
def test_off_is_refused_elsewhere_without_showing_secrets(monkeypatch, app_env):
    with pytest.raises(ValidationError, match="SUPERADMIN_MFA=false is allowed only") as error:
        load(monkeypatch, app_env, "false")
    assert "do-not-show" not in str(error.value)
