"""Prevent integration tests from reaching an existing user's database."""
from pathlib import Path
import os
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

marker = os.environ.get("CREDFLOW_TEST_MARKER")
valid = False
if marker:
    path = Path(marker)
    url = os.environ.get("DATABASE_URL", "")
    parsed = urlsplit(url)
    valid = (
        path.name == "disposable" and path.parent.name.startswith("credflow-test-")
        and path.is_file() and path.read_text(encoding="utf-8") == url
        and parsed.path == "/credflow_test" and parsed.hostname in (None, "127.0.0.1", "localhost")
        and os.environ.get("APP_ENV") == "test"
    )
if not valid:
    # Unit tests may import app modules but cannot inherit working database credentials.
    os.environ.update(
        DATABASE_URL="postgresql+psycopg://postgres:@127.0.0.1:1/credflow_test",
        DIRECT_DATABASE_URL="postgresql+psycopg://postgres:@127.0.0.1:1/credflow_test",
        APP_ENV="test", COOKIE_SECURE="false",
        SUPABASE_URL="https://placeholder.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="placeholder-only",
    )

def pytest_ignore_collect(collection_path):
    if not valid and "integration" in collection_path.parts:
        return True
    return None

def pytest_report_header():
    if not valid:
        return "Integration tests disabled; use python scripts/test_local.py for a disposable database."
