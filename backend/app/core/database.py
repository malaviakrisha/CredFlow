"""Database session and engine setup with SQLAlchemy 2.0."""

from typing import Generator
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from app.core.config import settings

def clean_database_url(url: str) -> str:
    """Normalize database URL for psycopg 3 (strip non-libpq params like pgbouncer)."""
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    # The project depends on psycopg 3, so explicitly select SQLAlchemy's
    # psycopg dialect instead of falling back to the legacy psycopg2 driver.
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    
    parsed = urlparse(url)
    if parsed.query:
        query_params = parse_qs(parsed.query)
        # Filter out options not accepted by libpq/psycopg3
        query_params.pop("pgbouncer", None)
        new_query = urlencode(query_params, doseq=True)
        url = urlunparse(parsed._replace(query=new_query))
    return url

# Clean runtime database URL
db_url = clean_database_url(settings.DATABASE_URL)

# Supabase pooler connections require SSL
connect_args = {}
if "supabase.com" in db_url:
    connect_args["sslmode"] = "require"

engine = create_engine(
    db_url,
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args=connect_args,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Dependency that yields a database session and ensures it closes after request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


