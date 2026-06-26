"""
Chat and conversation session HTTP endpoints.

Supports:
- Non-streaming JSON chat (fallback / testing)
- Server-Sent Events (SSE) streaming for the React UI
- Session reset (in-memory history; production would use Redis/DB)
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api.deps import get_current_user, get_rag_service, require_openai_key
from app.core.config import Settings, get_settings
from app.models.schemas import ChatRequest, ChatResponse
from app.services.account_store import AuthUser
from app.services.rag_service import RAGService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    settings: Settings = Depends(get_settings),
    rag: RAGService = Depends(get_rag_service),
    user: AuthUser = Depends(get_current_user),
) -> ChatResponse:
    """
    Synchronous chat: full answer returned in one JSON payload.

    The UI primarily uses ``/stream``; this route is useful for API clients and tests.
    """
    try:
        require_openai_key(settings)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    # Force non-stream path inside RAGService even if client sent stream=True.
    if request.stream:
        request = request.model_copy(update={"stream": False})
    return rag.chat(request, user_id=user.id)


@router.post("/stream")
async def chat_stream(
    request: ChatRequest,
    settings: Settings = Depends(get_settings),
    rag: RAGService = Depends(get_rag_service),
    user: AuthUser = Depends(get_current_user),
) -> StreamingResponse:
    """
    Stream assistant tokens via SSE (``text/event-stream``).

    Headers disable proxy buffering so tokens reach the browser immediately.
    Event types: ``meta`` (session + sources), ``token``, ``done``.
    """
    try:
        require_openai_key(settings)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return StreamingResponse(
        rag.chat_stream(request, user_id=user.id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # nginx: do not buffer SSE
        },
    )


@router.delete("/sessions/{session_id}", status_code=204)
def clear_session(
    session_id: str,
    rag: RAGService = Depends(get_rag_service),
    user: AuthUser = Depends(get_current_user),
) -> None:
    """Clear in-memory chat history when the user starts a new conversation."""
    _ = user
    rag.clear_session(session_id)
