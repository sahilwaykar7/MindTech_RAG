"""
Document management API: upload, list, re-index, delete.

Upload triggers the full ingestion pipeline synchronously in this demo;
production systems would typically enqueue a background job for large PDFs.
"""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.api.deps import get_ingestion_service, get_registry, require_openai_key
from app.core.config import Settings, get_settings
from app.models.schemas import DocumentInfo, DocumentListResponse, UploadResponse
from app.services.document_registry import DocumentRegistry
from app.services.ingestion_service import IngestionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=DocumentListResponse)
def list_documents(
    registry: DocumentRegistry = Depends(get_registry),
) -> DocumentListResponse:
    """List all known documents (newest first) for the sidebar."""
    docs = registry.list_all()
    return DocumentListResponse(documents=docs, total=len(docs))


@router.get("/{document_id}", response_model=DocumentInfo)
def get_document(
    document_id: str,
    registry: DocumentRegistry = Depends(get_registry),
) -> DocumentInfo:
    """Fetch metadata for a single document by UUID."""
    doc = registry.get(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    ingestion: IngestionService = Depends(get_ingestion_service),
    registry: DocumentRegistry = Depends(get_registry),
) -> UploadResponse:
    """
    Accept a PDF multipart upload, persist it, chunk, embed, and index in Chroma.

    Returns 400 for validation errors (wrong type, empty file, too large).
    Returns 503 if OpenAI is not configured.
    """
    try:
        require_openai_key(settings)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        doc_id = await ingestion.ingest_upload(file)
        doc = registry.get(doc_id)
        if not doc:
            raise HTTPException(status_code=500, detail="Document record missing")
        return UploadResponse(
            document=doc,
            message="Document uploaded and indexed successfully",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Upload failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/{document_id}/reindex", response_model=DocumentInfo)
def reindex_document(
    document_id: str,
    settings: Settings = Depends(get_settings),
    ingestion: IngestionService = Depends(get_ingestion_service),
    registry: DocumentRegistry = Depends(get_registry),
) -> DocumentInfo:
    """
    Re-run chunking and embedding on an existing stored PDF.

    Use after changing chunk settings or fixing a previously failed ingest.
    """
    try:
        require_openai_key(settings)
        ingestion.reindex_document(document_id)
        doc = registry.get(document_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        return doc
    except KeyError:
        raise HTTPException(status_code=404, detail="Document not found") from None
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: str,
    ingestion: IngestionService = Depends(get_ingestion_service),
) -> None:
    """Remove vectors, registry entry, and the PDF file from disk."""
    try:
        ingestion.delete_document(document_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Document not found") from None
