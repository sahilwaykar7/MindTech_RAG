"""
Pydantic request/response models (API contracts).

These schemas define the public shape of JSON over HTTP. They validate input,
generate OpenAPI documentation, and decouple transport layer from service internals.
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class DocumentStatus(str, Enum):
    """Lifecycle of a PDF from upload through vector indexing."""

    pending = "pending"
    processing = "processing"
    ready = "ready"
    failed = "failed"


class DocumentInfo(BaseModel):
    """Metadata for one uploaded PDF shown in the UI sidebar."""

    id: str
    filename: str
    status: DocumentStatus
    page_count: int | None = None
    chunk_count: int = 0
    file_size_bytes: int
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    """Paginated-style list wrapper (total enables future pagination without breaking clients)."""

    documents: list[DocumentInfo]
    total: int


class UploadResponse(BaseModel):
    """Returned after a successful upload + ingest."""

    document: DocumentInfo
    message: str


class UserInfo(BaseModel):
    """Authenticated user profile returned to the UI."""

    id: str
    name: str
    email: str
    created_at: datetime


class SignupRequest(BaseModel):
    """Create a local development account."""

    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=256)


class LoginRequest(BaseModel):
    """Log in with an existing local account."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=256)


class AuthResponse(BaseModel):
    """Bearer token plus user profile."""

    token: str
    user: UserInfo


class ChatMessageRole(str, Enum):
    """OpenAI-compatible chat roles."""

    user = "user"
    assistant = "assistant"
    system = "system"


class ChatMessage(BaseModel):
    """Single turn in a conversation."""

    role: ChatMessageRole
    content: str


class ChatTokenUsage(BaseModel):
    """Token counts for one LLM event."""

    input_tokens: int
    output_tokens: int
    total_tokens: int


class ChatRequest(BaseModel):
    """
    Incoming chat message from the UI.

    ``document_ids`` restricts vector search to selected PDFs; ``None`` searches all ready docs.
    ``stream`` on this model is legacy for a single endpoint; streaming uses ``/chat/stream``.
    """

    message: str = Field(..., min_length=1, max_length=8000)
    session_id: str | None = None
    document_ids: list[str] | None = Field(
        default=None,
        description="Restrict retrieval to these documents; null = all ready docs",
    )
    stream: bool = True


class SourceChunk(BaseModel):
    """One retrieved passage shown in the UI sources panel."""

    document_id: str
    filename: str
    page: int | None
    excerpt: str
    score: float


class ChatResponse(BaseModel):
    """Non-streaming chat completion with citations."""

    session_id: str
    message: ChatMessage
    sources: list[SourceChunk] = []
    usage: ChatTokenUsage | None = None
    session_total_tokens: int = 0


class UsageSummaryResponse(BaseModel):
    """Token totals for the authenticated user."""

    today: ChatTokenUsage
    monthly: ChatTokenUsage
    lifetime: ChatTokenUsage


class HealthResponse(BaseModel):
    """Used by the UI status bar to show API and OpenAI readiness."""

    status: str
    app: str
    openai_configured: bool
    documents_ready: int
