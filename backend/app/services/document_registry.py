"""
File-backed catalog of uploaded PDFs.

Tracks status (pending → processing → ready/failed), paths on disk, and counts.
A JSON file is used instead of SQL in this demo for zero external dependencies;
production would use PostgreSQL with transactional updates.

PDF bytes live in ``data/uploads/{id}_{sanitized_filename}``.
"""

import json
import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings
from app.models.schemas import DocumentInfo, DocumentStatus

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    """Timezone-aware timestamps for consistent API serialization."""
    return datetime.now(timezone.utc)


class DocumentRegistry:
    """
    CRUD for document metadata persisted in ``data/documents.json``.

    Thread safety: single-process demo; production needs file locking or a database.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._registry_path = settings.data_dir / "documents.json"
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        if not self._registry_path.exists():
            self._save({})

    def _load(self) -> dict[str, dict]:
        with open(self._registry_path, encoding="utf-8") as f:
            return json.load(f)

    def _save(self, data: dict[str, dict]) -> None:
        with open(self._registry_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)

    def list_all(self) -> list[DocumentInfo]:
        """All documents, newest first (matches UI sidebar order)."""
        raw = self._load()
        docs = [DocumentInfo(**item) for item in raw.values()]
        return sorted(docs, key=lambda d: d.created_at, reverse=True)

    def get(self, document_id: str) -> DocumentInfo | None:
        raw = self._load()
        item = raw.get(document_id)
        return DocumentInfo(**item) if item else None

    def create_pending(self, filename: str, file_size_bytes: int) -> DocumentInfo:
        """
        Register a new upload before processing starts.

        Status ``pending`` becomes ``processing`` when ingestion begins.
        """
        doc_id = str(uuid.uuid4())
        now = _utc_now()
        doc = DocumentInfo(
            id=doc_id,
            filename=filename,
            status=DocumentStatus.pending,
            file_size_bytes=file_size_bytes,
            created_at=now,
            updated_at=now,
        )
        raw = self._load()
        raw[doc_id] = doc.model_dump(mode="json")
        self._save(raw)
        return doc

    def update(self, document_id: str, **fields) -> DocumentInfo:
        """
        Patch metadata fields (status, chunk_count, error_message, etc.).

        Raises:
            KeyError: Unknown document id.
        """
        raw = self._load()
        if document_id not in raw:
            raise KeyError(f"Document {document_id} not found")
        raw[document_id].update(fields)
        raw[document_id]["updated_at"] = _utc_now().isoformat()
        self._save(raw)
        return DocumentInfo(**raw[document_id])

    def delete(self, document_id: str) -> bool:
        """
        Remove registry row and delete the PDF file from disk.

        Returns:
            False if id was not found; True if deleted.
        """
        raw = self._load()
        if document_id not in raw:
            return False
        path = self.file_path(document_id)
        if path.exists():
            path.unlink()
        del raw[document_id]
        self._save(raw)
        return True

    def file_path(self, document_id: str) -> Path:
        """
        Resolve on-disk path for a document's PDF.

        Filename is sanitized to prevent path traversal from malicious upload names.
        """
        doc = self.get(document_id)
        if not doc:
            raise KeyError(document_id)
        safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in doc.filename)
        return self._settings.upload_dir / f"{document_id}_{safe_name}"

    def clear_all_data(self) -> None:
        """Wipe uploads and registry (dev/test helper; not exposed via API)."""
        if self._settings.upload_dir.exists():
            shutil.rmtree(self._settings.upload_dir)
        self._settings.upload_dir.mkdir(parents=True, exist_ok=True)
        self._save({})
