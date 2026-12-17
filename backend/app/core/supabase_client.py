"""Supabase Cloud Object Storage Integration and Fallback Storage Handler."""

from pathlib import Path
from typing import Any, Optional
from uuid import UUID
from app.core.config import settings

# Attempt to import Supabase SDK
try:
    from supabase import create_client, Client
except ImportError:
    create_client = None
    Client = None


class StorageUnavailable(Exception):
    """Private document storage is not available."""


class SupabaseStorageService:
    """Manages file uploads to Supabase Storage with graceful fallback for local development."""

    _client: Optional[Any] = None

    @classmethod
    def get_client(cls) -> Optional[Any]:
        """Initialize and return Supabase client if valid credentials exist."""
        if cls._client is not None:
            return cls._client

        # Check if real credentials are provided
        is_placeholder = (
            not settings.SUPABASE_URL
            or "[YOUR-PROJECT-REF]" in settings.SUPABASE_URL
            or "placeholder" in settings.SUPABASE_URL
            or not settings.SUPABASE_SERVICE_ROLE_KEY
            or "[YOUR-SUPABASE-SERVICE-ROLE-KEY]" in settings.SUPABASE_SERVICE_ROLE_KEY
            or "placeholder" in settings.SUPABASE_SERVICE_ROLE_KEY
        )

        if not is_placeholder and create_client is not None:
            try:
                cls._client = create_client(
                    settings.SUPABASE_URL,
                    settings.SUPABASE_SERVICE_ROLE_KEY,
                )
                return cls._client
            except Exception:
                return None
        return None

    @staticmethod
    def local_storage_allowed() -> bool:
        """Local storage is a deliberate development-only escape hatch."""
        return settings.APP_ENV.strip().lower() in {"development", "test", "testing"}

    @classmethod
    def local_path(cls, storage_path: str) -> Optional[Path]:
        if not cls.local_storage_allowed():
            return None
        parts = storage_path.split("/")
        if len(parts) != 2 or any(
            part in {"", ".", ".."} or "\\" in part for part in parts
        ):
            return None
        root = Path(getattr(settings, "DOCUMENTS_LOCAL_ROOT", "uploads/documents")).resolve()
        candidate = (root / parts[0] / parts[1]).resolve()
        if candidate.parent != root / parts[0]:
            return None
        return candidate

    @classmethod
    def upload_file(
        cls,
        user_id: UUID,
        document_id: UUID,
        filename: str,
        content: bytes,
        content_type: str,
    ) -> str:
        extension = {
            "application/pdf": ".pdf",
            "image/jpeg": ".jpg",
            "image/png": ".png",
        }[content_type]
        storage_path = f"{user_id}/{document_id}{extension}"
        client = cls.get_client()

        if client is not None:
            try:
                client.storage.from_(settings.SUPABASE_DOCUMENTS_BUCKET).upload(
                    path=storage_path,
                    file=content,
                    file_options={"content-type": content_type},
                )
                return storage_path
            except Exception:
                if not cls.local_storage_allowed():
                    raise StorageUnavailable() from None

        local_path = cls.local_path(storage_path)
        if local_path is None:
            raise StorageUnavailable()
        try:
            local_path.parent.mkdir(parents=True, exist_ok=True)
            local_path.write_bytes(content)
        except OSError:
            raise StorageUnavailable() from None
        return storage_path

    @classmethod
    def read_file(cls, storage_path: str) -> bytes:
        local_path = cls.local_path(storage_path)
        if local_path is not None and local_path.is_file():
            try:
                with local_path.open("rb") as stream:
                    return stream.read(settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024 + 1)
            except OSError:
                raise StorageUnavailable() from None
        client = cls.get_client()
        if client is None:
            raise StorageUnavailable()
        try:
            return client.storage.from_(settings.SUPABASE_DOCUMENTS_BUCKET).download(storage_path)
        except Exception:
            raise StorageUnavailable() from None

    @classmethod
    def delete_new_upload(cls, storage_path: str) -> None:
        """Best-effort cleanup of just-created objects when their DB write fails."""
        local_path = cls.local_path(storage_path)
        if local_path is not None and local_path.is_file():
            local_path.unlink(missing_ok=True)
            return
        client = cls.get_client()
        if client is not None:
            client.storage.from_(settings.SUPABASE_DOCUMENTS_BUCKET).remove([storage_path])

    @classmethod
    def get_signed_url(cls, storage_path: str, expires_in_seconds: int = 900) -> Optional[str]:
        client = cls.get_client()
        if client is not None:
            try:
                result = client.storage.from_(settings.SUPABASE_DOCUMENTS_BUCKET).create_signed_url(
                    path=storage_path,
                    expires_in=expires_in_seconds,
                )
                if isinstance(result, dict):
                    return result.get("signedURL")
                return getattr(result, "signed_url", None)
            except Exception:
                pass
        return None
