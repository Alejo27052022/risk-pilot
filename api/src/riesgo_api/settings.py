from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://riesgo:cambiar@localhost:5432/riesgo"
    secret_key: str = ""
    fernet_key: str = ""
    session_hours: int = 12
    cors_origins: str = "http://localhost:3000"
    cookie_secure: bool = False  # True detrás de HTTPS
    vapid_public_key: str = ""  # Web Push (F5)
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:usuario@example.com"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
