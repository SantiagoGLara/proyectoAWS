"""Configuración centralizada mediante variables de entorno (sin secretos embebidos)."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "local"
    app_port: int = 8000
    log_level: str = "INFO"

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    rate_limit_per_minute: int = 60
    cors_allowed_origins: str = "https://localhost:8443"

    pg_host: str = "postgres"
    pg_port: int = 5432
    pg_database: str = "medistock_db"
    pg_app_user: str = "medistock_app"
    pg_app_password: str
    pg_ssl_mode: str = "verify-full"
    pg_ssl_root_cert: str = ""

    aws_region: str = "us-east-1"
    dynamodb_table_name: str = "medistock_eventos_auditoria"
    dynamodb_endpoint_url: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
