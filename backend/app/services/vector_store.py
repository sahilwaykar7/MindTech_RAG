"""
ChromaDB vector storage and similarity search.

We store OpenAI-generated embeddings with metadata (document id, filename, page)
so retrieval can filter by PDF and the UI can show citations.

Index space is cosine distance; query results convert distance to a 0–1 relevance score.
"""

import logging
import uuid
from dataclasses import dataclass

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import Settings
from app.services.chunking import TextChunk

logger = logging.getLogger(__name__)

# Single collection for all tenants in this demo; production would partition per user/org.
COLLECTION_NAME = "mindtech_documents"


@dataclass
class RetrievedChunk:
    """One hit from vector search, ready for LLM context and API response mapping."""

    document_id: str
    filename: str
    text: str
    page: int | None
    score: float
    rerank_score: float = 0.0
    source_title: str = ""  


class VectorStore:
    """
    Persistent Chroma client wrapper.

    Uses ``PersistentClient`` so vectors survive server restarts under ``data/chroma/``.
    """

    def __init__(self, settings: Settings) -> None:
        settings.chroma_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(settings.chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(
        self,
        document_id: str,
        filename: str,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
    ) -> int:
        """
        Insert chunk vectors for one document.

        Args:
            document_id: UUID from document registry.
            filename: Original PDF name for citations.
            chunks: Text segments from chunking service.
            embeddings: Parallel list of vectors from OpenAI.

        Returns:
            Number of vectors stored.

        Raises:
            ValueError: If chunk and embedding counts differ.
        """
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings length mismatch")

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict] = []

        for chunk, vector in zip(chunks, embeddings):
            # Unique id per chunk; suffix avoids collisions on re-index.
            chunk_id = f"{document_id}_{chunk.chunk_index}_{uuid.uuid4().hex[:8]}"
            ids.append(chunk_id)
            documents.append(chunk.text)
            metadatas.append(
                {
                    "document_id": document_id,
                    "filename": filename,
                    "page": chunk.page_number if chunk.page_number is not None else -1,
                    "chunk_index": chunk.chunk_index,
                    "source_title": chunk.source_title,
                }
            )

        self._collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
        return len(ids)

    def delete_by_document(self, document_id: str) -> None:
        """Remove all vectors for a document (before re-index or on delete)."""
        existing = self._collection.get(where={"document_id": document_id})
        if existing["ids"]:
            self._collection.delete(ids=existing["ids"])

    def query(
        self,
        query_embedding: list[float],
        top_k: int,
        document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """
        Approximate nearest neighbor search (HNSW) over stored chunk embeddings.

        Args:
            query_embedding: User question vector from EmbeddingService.
            top_k: Maximum chunks to return (from settings.retrieval_top_k).
            document_ids: If set, only search within these PDFs (UI filter).

        Returns:
            Chunks ordered by similarity (higher score = more relevant).
        """
        where_filter = None
        if document_ids:
            where_filter = {"document_id": {"$in": document_ids}}

        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        chunks: list[RetrievedChunk] = []
        if not results["ids"] or not results["ids"][0]:
            return chunks

        for doc_text, meta, distance in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            page_raw = meta.get("page", -1)
            page = int(page_raw) if page_raw is not None and int(page_raw) > 0 else None
            # Chroma cosine distance: 0 = identical; map to intuitive 0–1 score for UI.
            score = max(0.0, 1.0 - float(distance))
            chunks.append(
                RetrievedChunk(
                    document_id=str(meta["document_id"]),
                    filename=str(meta["filename"]),
                    text=doc_text,
                    page=page,
                    score=round(score, 4),
                    source_title=str(meta.get("source_title", "")),
                )
            )
        return chunks

    def count_by_document(self, document_id: str) -> int:
        """Return how many vectors exist for a document (for registry chunk_count)."""
        result = self._collection.get(where={"document_id": document_id})
        return len(result["ids"]) if result["ids"] else 0
