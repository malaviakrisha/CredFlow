"""Supabase Cloud Object Storage Integration and Fallback Storage Handler."""

import io
import os
import uuid
from typing import Any, Optional
from uuid import UUID
from app.core.config import settings

# Attempt to import Supabase SDK
try:
    from supabase import create_client, Client
except ImportError:
    create_client = None
    Client = None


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

    @classmethod
    def upload_file(
        cls,
        user_id: UUID,
        document_id: UUID,
        filename: str,
        content: bytes,
        content_type: str,
    ) -> str:
        """Upload raw document file to storage and return storage path."""
        storage_path = f"{user_id}/{document_id}_{filename}"
        client = cls.get_client()

        if client is not None:
            try:
                bucket = settings.SUPABASE_DOCUMENTS_BUCKET
                client.storage.from_(bucket).upload(
                    path=storage_path,
                    file=content,
                    file_options={"content-type": content_type, "upsert": "true"},
                )
                return storage_path
            except Exception:
                # If cloud upload fails, continue with local fallback
                pass

        # Fallback local file storage
        local_dir = os.path.join("uploads", "documents", str(user_id))
        os.makedirs(local_dir, exist_ok=True)
        local_path = os.path.join(local_dir, f"{document_id}_{filename}")
        with open(local_path, "wb") as f:
            f.write(content)

        return storage_path

    @classmethod
    def get_signed_url(
        cls,
        storage_path: str,
        expires_in_seconds: int = 900,
    ) -> str:
        """Generate a time-limited signed URL (default 15 minutes / 900 seconds) for secure preview."""
        client = cls.get_client()
        if client is not None:
            try:
                bucket = settings.SUPABASE_DOCUMENTS_BUCKET
                res = client.storage.from_(bucket).create_signed_url(
                    path=storage_path,
                    expires_in=expires_in_seconds,
                )
                if isinstance(res, dict) and "signedURL" in res:
                    return res["signedURL"]
                elif hasattr(res, "signed_url"):
                    return res.signed_url
            except Exception:
                pass

        # Fallback local preview URL
        return f"http://localhost:8000/api/v1/documents/preview/{storage_path}"
