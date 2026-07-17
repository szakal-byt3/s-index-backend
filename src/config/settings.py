from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    openalex_api_key: str | None = None
    # Older configs (including possibly prod) used OPENALEX_EMAIL for this.
    openalex_mailto: str | None = Field(
        default=None,
        validation_alias=AliasChoices("openalex_mailto", "openalex_email"),
    )
    allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("openalex_api_key", "openalex_mailto")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        # Parity with the old _env() reader: strip whitespace, treat "" as unset.
        if value is None:
            return None
        return value.strip() or None


settings = Settings()
