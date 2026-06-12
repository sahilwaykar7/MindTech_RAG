"""
PDF ingestion pipeline orchestration.

Coordinates: save file → extract text → chunk → batch embed → store in Chroma.
Updates document registry status so the UI can show processing progress.

Failures mark the document as ``failed`` and roll back partial vectors when possible.
"""

import logging
import shutil
from pathlib import Path

from fastapi import UploadFile

from app.core.config import Settings
from app.models.schemas import DocumentStatus
from app.services.chunking import chunk_pages
from app.services.document_registry import DocumentRegistry
from app.services.embedding_service import EmbeddingService
from app.services.pdf_loader import extract_text_from_pdf
from app.services.vector_store import VectorStore

logger = logging.getLogger(__name__)

# OpenAI embeddings API accepts multiple inputs per call; batching reduces round trips.
BATCH_SIZE = 64


class IngestionService:
    """End-to-end handler for document upload, indexing, re-index, and deletion."""

    def __init__(
        self,
        settings: Settings,
        registry: DocumentRegistry,
        embeddings: EmbeddingService,
        vector_store: VectorStore,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._embeddings = embeddings
        self._vector_store = vector_store

    async def ingest_upload(self, upload: UploadFile) -> str:
        """
        Process one uploaded PDF from the multipart request.

        Args:
            upload: FastAPI UploadFile from ``/documents/upload``.

        Returns:
            New document UUID.

        Raises:
            ValueError: Validation errors (type, size, empty).
            Exception: Processing errors after marking document failed.
        """
        filename = upload.filename or "document.pdf"
        if not filename.lower().endswith(".pdf"):
            raise ValueError("Only PDF files are supported")

        content = await upload.read()
        if len(content) > self._settings.max_upload_bytes:
            raise ValueError(
                f"File exceeds maximum size of {self._settings.max_upload_mb} MB"
            )
        if not content:
            raise ValueError("Uploaded file is empty")

        doc = self._registry.create_pending(filename, len(content))
        dest = self._registry.file_path(doc.id)
        dest.write_bytes(content)

        try:
            self._registry.update(doc.id, status=DocumentStatus.processing)
            page_count = self._process_file(doc.id, dest, filename)
            chunk_count = self._vector_store.count_by_document(doc.id)
            self._registry.update(
                doc.id,
                status=DocumentStatus.ready,
                chunk_count=chunk_count,
                page_count=page_count,
                error_message=None,
            )
            logger.info("Ingested document %s (%s chunks)", doc.id, chunk_count)
            return doc.id
        except Exception as exc:
            logger.exception("Ingestion failed for %s", doc.id)
            self._vector_store.delete_by_document(doc.id)
            self._registry.update(
                doc.id,
                status=DocumentStatus.failed,
                error_message=str(exc),
            )
            raise

    def _process_file(self, document_id: str, path: Path, filename: str) -> int:
        """
        Core indexing steps for a PDF already on disk.

        Returns:
            Total page count from the PDF reader (including empty pages).
        """
        pages, page_count = extract_text_from_pdf(path)
        chunks = chunk_pages(
            pages,
            chunk_size_tokens=self._settings.chunk_size_tokens,
            chunk_overlap_tokens=self._settings.chunk_overlap_tokens,
            encoding_name=self._settings.chunk_encoding,
        )
        # Clear stale vectors before re-adding (idempotent re-index).
        self._vector_store.delete_by_document(document_id)

        texts = [c.text for c in chunks]
        all_embeddings: list[list[float]] = []
        for i in range(0, len(texts), BATCH_SIZE):
            batch = texts[i : i + BATCH_SIZE]
            all_embeddings.extend(self._embeddings.embed_texts(batch))

        self._vector_store.add_chunks(
            document_id=document_id,
            filename=filename,
            chunks=chunks,
            embeddings=all_embeddings,
        )
        return page_count

    def delete_document(self, document_id: str) -> None:
        """Remove vectors and registry entry (and PDF file via registry.delete)."""
        self._vector_store.delete_by_document(document_id)
        self._registry.delete(document_id)

    def reindex_document(self, document_id: str) -> None:
        """
        Re-chunk and re-embed an existing PDF without re-uploading bytes.

        Raises:
            KeyError: Unknown document.
            FileNotFoundError: PDF missing from uploads folder.
        """
        doc = self._registry.get(document_id)
        if not doc:
            raise KeyError(document_id)
        path = self._registry.file_path(document_id)
        if not path.exists():
            raise FileNotFoundError("Stored PDF not found")
        self._registry.update(document_id, status=DocumentStatus.processing)
        try:
            page_count = self._process_file(document_id, path, doc.filename)
            chunk_count = self._vector_store.count_by_document(document_id)
            self._registry.update(
                document_id,
                status=DocumentStatus.ready,
                chunk_count=chunk_count,
                page_count=page_count,
                error_message=None,
            )
        except Exception as exc:
            self._registry.update(
                document_id,
                status=DocumentStatus.failed,
                error_message=str(exc),
            )
            raise
