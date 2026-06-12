"""
OpenAI embedding API integration.

Converts text chunks and user queries into dense vectors stored in ChromaDB.
We use the same embedding model for ingest and query so cosine similarity is meaningful.
"""

import logging

from openai import OpenAI

from app.core.config import Settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    Thin wrapper around OpenAI ``embeddings.create``.

    Keeps the OpenAI client and model name in one place for easier testing/mocking.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = OpenAI(api_key=settings.openai_api_key)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """
        Embed a batch of strings (document chunks during ingestion).

        Args:
            texts: Non-empty list of chunk bodies.

        Returns:
            List of embedding vectors in the same order as ``texts``.
        """
        if not texts:
            return []
        response = self._client.embeddings.create(
            model=self._settings.openai_embedding_model,
            input=texts,
        )
        return [item.embedding for item in response.data]

    def embed_query(self, question: str) -> list[float]:
        """
        Embed a single user question for vector similarity search.

        Args:
            question: Raw user message from chat.

        Returns:
            One embedding vector.
        """
        vectors = self.embed_texts([question])
        return vectors[0]
