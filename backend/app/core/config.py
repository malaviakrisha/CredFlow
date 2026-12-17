"""Application Configuration via Pydantic Settings."""

from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_ENV: str = "development"
    APP_NAME: str = "CredFlow"
    DEBUG: bool = True
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = "credflow-super-secret-development-key-replace-in-prod"

    # Supabase PostgreSQL Database URLs
    # Runtime: Transaction pooler (Port 6543)
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/credflow"
    # Migrations: Direct connection (Port 5432)
    DIRECT_DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/credflow"

    # Supabase Storage & API Keys
    SUPABASE_URL: str = "https://placeholder.supabase.co"
    SUPABASE_KEY: str = "placeholder-anon-key"
    SUPABASE_SERVICE_ROLE_KEY: str = "placeholder-service-role-key"
    SUPABASE_DOCUMENTS_BUCKET: str = "credflow-documents"

    # Security & Session Cookie
    SESSION_COOKIE_NAME: str = "credflow_session"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # Document & File Upload Limits
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_EXTENSIONS: str = "pdf,jpg,jpeg,png"

    @property
    def allowed_extensions_list(self) -> List[str]:
        return [ext.strip().lower() for ext in self.ALLOWED_EXTENSIONS.split(",")]

    model_config = SettingsConfigDict(
        env_file=("../env.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

