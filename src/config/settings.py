from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    openalex_api_key: str | None = None
    openalex_mailto: str | None = None
    openalex_cache_ttl_seconds: int = 86400
    allowed_origins: list[str]
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()