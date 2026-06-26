"""
FastAPI dependency injection providers.

Exposes cached singletons for services (registry, vector store, RAG, ingestion).
Using ``@lru_cache`` avoids reconnecting to Chroma or re-reading settings on
every request while keeping route handlers thin and testable.
"""

from functools import lru_cache

from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings
from app.services.account_store import AccountStore, AuthUser
from app.services.document_registry import DocumentRegistry
from app.services.embedding_service import EmbeddingService
from app.services.ingestion_service import IngestionService
from app.services.rag_service import RAGService
from app.services.vector_store import VectorStore
from app.services.reranker_service import RerankerService
from app.services.chat_memory import SummaryBufferMemory
from app.services.query_rewriter import QueryRewriter
from openai import OpenAI


@lru_cache
def get_account_store() -> AccountStore:
    """SQLite account, auth session, chat history, and usage store."""
    return AccountStore(get_settings().sqlite_path)


def get_current_user(
    authorization: str | None = Header(default=None),
    accounts: AccountStore = Depends(get_account_store),
) -> AuthUser:
    """Resolve the authenticated user from a Bearer token."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login required.",
        )

    token = authorization.split(" ", 1)[1].strip()
    user = accounts.user_for_token(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired login.",
        )

    return user

@lru_cache
def get_registry() -> DocumentRegistry:
    """Document metadata store (JSON file + PDF paths on disk)."""
    return DocumentRegistry(get_settings())


@lru_cache
def get_vector_store() -> VectorStore:
    """Persistent ChromaDB client for chunk embeddings."""
    return VectorStore(get_settings())


@lru_cache
def get_embedding_service() -> EmbeddingService:
    """OpenAI embedding API wrapper."""
    settings = get_settings()
    return EmbeddingService(settings)


@lru_cache
def get_ingestion_service() -> IngestionService:
    """Orchestrates upload → parse → chunk → embed → index pipeline."""
    settings = get_settings()
    return IngestionService(
        settings,
        get_registry(),
        get_embedding_service(),
        get_vector_store(), 
    )


@lru_cache
def get_rag_service() -> RAGService:
    """Retrieval + chat completion for Q&A endpoints."""
    settings = get_settings()
    return RAGService(
        settings,
        registry=get_registry(),
        embeddings=get_embedding_service(),
        vector_store=get_vector_store(),
        reranker=get_reranker_service(),
        memory=get_memory_service(),
        query_rewriter = get_query_rewriter(),
        accounts=get_account_store(),

    )


@lru_cache
def get_reranker_service() -> RerankerService:
    """Cross-Encoder reranker service."""
    return RerankerService(settings=get_settings())


@lru_cache
def get_memory_service() -> SummaryBufferMemory:
    settings = get_settings()

    return SummaryBufferMemory(
        client=OpenAI(api_key=settings.openai_api_key),
        model=settings.openai_chat_model,
        recent_messages=4,
        summarize_after_messages=8,
        summary_max_tokens=300,
        max_summary_chars=settings.memory_max_summary_chars,
    )

@lru_cache
def get_query_rewriter() -> QueryRewriter:
    settings = get_settings()

    return QueryRewriter(
        client=OpenAI(api_key = settings.openai_api_key),
        model = settings.query_rewrite_model,
    )


def require_openai_key(settings: Settings) -> None:
    """
    Guard expensive OpenAI calls when the API key is missing or still a placeholder.

    Raises:
        ValueError: If ``OPENAI_API_KEY`` is unset or equals the example placeholder.
    """
    if not settings.openai_api_key or settings.openai_api_key.startswith("sk-your"):
        raise ValueError(
            "OPENAI_API_KEY is not configured. Set it in your .env file at the project root."
        )
