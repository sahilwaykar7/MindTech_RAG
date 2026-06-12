"""
MindTech RAG backend application package.

This package implements the server-side RAG pipeline:
PDF ingestion → chunking → OpenAI embeddings → ChromaDB storage → retrieval → chat.

The FastAPI entry point is ``app.main:app``. Business logic lives under
``app.services``; HTTP contracts under ``app.api`` and ``app.models``.
"""
