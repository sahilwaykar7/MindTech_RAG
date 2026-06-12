"""
Health and readiness endpoints.

No authentication in this demo app; health is public so the React UI can
poll connectivity and show whether OpenAI is configured before the user chats.
"""

from fastapi import APIRouter, Depends

from app.api.deps import get_registry
from app.core.config import Settings, get_settings
from app.models.schemas import DocumentStatus, HealthResponse
from app.services.document_registry import DocumentRegistry

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
    registry: DocumentRegistry = Depends(get_registry),
) -> HealthResponse:
    """
    Return service status for monitoring and the frontend status indicators.

    ``openai_configured`` is False when the key is missing or still the .env.example placeholder.
    ``documents_ready`` counts PDFs that completed indexing and can be queried.
    """
    ready = sum(
        1 for d in registry.list_all() if d.status == DocumentStatus.ready
    )
    key_ok = bool(settings.openai_api_key) and not settings.openai_api_key.startswith(
        "sk-your"
    )
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        openai_configured=key_ok,
        documents_ready=ready,
    )
