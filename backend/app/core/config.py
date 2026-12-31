from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


APP_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
BACKEND_ENV_FILE = APP_ENV_FILE.parent.parent / ".env"


class Settings(BaseSettings):
    DATABASE_URL: str

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = Field(default=30, gt=0)
    PASSWORD_RESET_URL: str = "http://localhost:5173/reset-password"
    SMTP_HOST: str | None = None
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: SecretStr | None = None
    SMTP_FROM_ADDRESS: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SMTP_FROM_ADDRESS", "SMTP_FROM"),
    )
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    ATTACHMENT_STORAGE_PATH: Path = Path("received_files")
    MAX_ATTACHMENT_SIZE_BYTES: int = Field(
        default=10 * 1024 * 1024,
        gt=0,
    )

    @property
    def smtp_configured(self) -> bool:
        return bool(self.SMTP_HOST and self.SMTP_FROM_ADDRESS)

    model_config = SettingsConfigDict(
        env_file=(APP_ENV_FILE, BACKEND_ENV_FILE),
        env_file_encoding="utf-8"
    )


settings = Settings()