"""
FastAPI application factory and HTTP entry point.

Responsibilities:
- Configure logging, CORS, and API routing
- Ensure persistent data directories exist at startup (uploads, Chroma, registry)
- Expose OpenAPI docs at /docs for development and integration testing

We use a factory (``create_app``) so tests or ASGI servers can instantiate
the app without side effects at import time, except for the module-level
``app`` instance used by uvicorn.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.deps import get_account_store
from app.core.config import get_settings
from app.core.logging import setup_logging


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """
    Application lifespan hook.

  Runs once when the server starts. Creates on-disk folders before any
  upload or vector operation to avoid race errors on first request.
    """
    settings = get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    get_account_store().init_db()
    yield


def create_app() -> FastAPI:
    """
    Build and configure the FastAPI application.

    Returns:
        Configured FastAPI instance with CORS, versioned API router, and health root.
    """
    settings = get_settings()
    setup_logging(settings.debug)

    app = FastAPI(
        title=settings.app_name,
        description="Production-ready RAG API for PDF document Q&A",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS allows the Vite dev server (and Docker nginx) to call the API from the browser.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/")
    def root():
        """Lightweight index for operators; points to interactive API docs."""
        return {
            "app": settings.app_name,
            "docs": "/docs",
            "api": settings.api_prefix,
        }

    return app


# Uvicorn convention: ``uvicorn app.main:app``
app = create_app()
