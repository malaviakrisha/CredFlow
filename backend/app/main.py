"""FastAPI application factory and main entrypoint."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import ProgrammingError

from app.core.config import settings
from app.api.v1.router import api_router


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: pool checks / setup
    yield
    # Shutdown


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Powered Financial Document Processing & Profitability Intelligence Platform for Freelancers",
    version="0.1.0",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan,
)

# CORS Middleware (credentials allowed for cookie-based authentication)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Validation Error Handler with standard JSON envelope
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Input validation failed.",
                # Never reflect raw submitted values (which can contain credentials).
                "details": [
                    {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
                    for error in exc.errors()
                ],
            }
        },
    )


@app.exception_handler(ProgrammingError)
async def handle_database_schema_error(request: Request, exc: ProgrammingError):
    sqlstate = getattr(exc.orig, "sqlstate", None)
    if sqlstate not in {"42703", "42P01"}:  # undefined column / undefined table
        raise exc

    # Don't return SQL, database identifiers, or submitted values to the client.
    route = getattr(request.scope.get("route"), "path", "unknown")
    logger.error("Database schema mismatch (SQLSTATE %s) for %s %s", sqlstate, request.method, route)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "error": {
                "code": "DATABASE_SCHEMA_MISMATCH",
                "message": "CredFlow's database is not ready for this app version. Contact your administrator before retrying.",
            },
        },
    )


# Health check endpoint
@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
    }


# Mount v1 REST API routes
app.include_router(api_router, prefix=settings.API_V1_STR)

