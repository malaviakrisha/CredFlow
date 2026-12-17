"""Application Configuration via Pydantic Settings."""

from typing import List, Literal
from urllib.parse import urlsplit
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_ENV: str = "development"
    APP_NAME: str = "CredFlow"
    DEBUG: bool = True
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = "credflow-super-secret-development-key-replace-in-prod"
    # Comma-separated exact browser origins. Browser same-origin requests need no CORS.
    CORS_ALLOWED_ORIGINS: str = ""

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
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # Document & File Upload Limits
    DOCUMENTS_LOCAL_ROOT: str = "uploads/documents"
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_EXTENSIONS: str = "pdf,jpg,jpeg,png"

    @property
    def cors_allowed_origins(self) -> list[str]:
        if self.CORS_ALLOWED_ORIGINS.strip():
            return list(dict.fromkeys(
                value.strip().rstrip("/")
                for value in self.CORS_ALLOWED_ORIGINS.split(",")
                if value.strip()
            ))
        if self.APP_ENV.strip().lower() in {"development", "test", "testing"}:
            return ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"]
        return []

    @model_validator(mode="after")
    def validate_browser_configuration(self):
        production = self.APP_ENV.strip().lower() in {"production", "prod", "staging"}
        if self.COOKIE_SAMESITE == "none" and not self.COOKIE_SECURE:
            raise ValueError("SameSite=None requires secure HTTPS cookies.")
        if production and not self.COOKIE_SECURE:
            raise ValueError("Enable secure HTTPS session cookies outside development.")
        if production and (
            len(self.SECRET_KEY.strip()) < 32
            or self.SECRET_KEY.startswith(("credflow-super-secret-development", "change-this-"))
        ):
            raise ValueError("Configure a strong, unique session signing key outside development.")
        for origin in self.cors_allowed_origins:
            parsed = urlsplit(origin)
            allowed_scheme = parsed.scheme == "https" or (parsed.scheme == "http" and not production)
            if (
                not allowed_scheme or not parsed.hostname or parsed.username or parsed.password
                or parsed.path or parsed.query or parsed.fragment or "*" in origin
            ):
                raise ValueError("CORS_ALLOWED_ORIGINS must contain exact browser origins.")
        return self

    @property
    def allowed_extensions_list(self) -> List[str]:
        return [ext.strip().lower() for ext in self.ALLOWED_EXTENSIONS.split(",")]

    model_config = SettingsConfigDict(
        env_file=("../env.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )


settings = Settings()

