"""The only place the API and worker read settings from."""

from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    # Unknown variables in .env are ignored. Errors never show the values, which hold secrets.
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str
    app_version: str
    app_env: str
    app_timezone: str
    api_port: int
    cors_origins: str  # comma-separated

    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: SecretStr = SecretStr("")
    database_url: SecretStr = SecretStr("")
    worker_database_url: SecretStr = SecretStr("")

    encryption_key: SecretStr = SecretStr("")  # encrypts WhatsApp secrets
    web_url: str = "http://localhost:3000"
    api_url: str = "http://localhost:8000"  # public address, shown as the WhatsApp webhook
    whatsapp_mode: str = "fake"  # fake or meta

    ai_provider: str = "gemini"
    ai_api_key: SecretStr = SecretStr("")
    ai_chat_model: str = ""
    ai_embedding_model: str = ""

    superadmin_mfa: bool = True  # the superadmin's authenticator code
    test_account_password: SecretStr = SecretStr("")  # development only

    @model_validator(mode="after")
    def keep_mfa_outside_development(self):
        if not self.superadmin_mfa and self.app_env != "development":
            raise ValueError(
                "SUPERADMIN_MFA=false is allowed only when APP_ENV is development."
                " Set it to true or remove it."
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
