# MindTech RAG — Architecture

## Overview

MindTech RAG is a production-oriented Retrieval-Augmented Generation (RAG) application. Users upload text-based PDFs, which are chunked, embedded with OpenAI, and stored in a persistent vector database. The chat interface retrieves relevant chunks and streams grounded answers with source citations.

```
┌─────────────┐     REST / SSE      ┌────────────────────────────────────────┐
│  React UI   │ ◄─────────────────► │           FastAPI Backend              │
│  (Vite)     │                     │  ┌────────────┐  ┌─────────────────┐   │
└─────────────┘                     │  │ API Layer  │  │ Service Layer   │   │
                                    │  └─────┬──────┘  └────────┬────────┘   │
                                    │        │                    │          │
                                    │        ▼                    ▼          │
                                    │  Ingestion ──► ChromaDB ◄── RAG        │
                                    │        │           ▲          │        │
                                    │        ▼           │          ▼        │
                                    │  PDF Parser    Embeddings   OpenAI Chat│
                                    └────────────────────────────────────────┘
```

## Layer responsibilities


| Layer                          | Responsibility                                                         |
| ------------------------------ | ---------------------------------------------------------------------- |
| **API** (`app/api/`)           | HTTP routes, validation, dependency injection, SSE streaming           |
| **Services** (`app/services/`) | Business logic: PDF extraction, chunking, embeddings, vector CRUD, RAG |
| **Core** (`app/core/`)         | Configuration, logging                                                 |
| **Models** (`app/models/`)     | Pydantic schemas for API contracts                                     |
| **Frontend** (`frontend/src/`) | Interactive UI, document management, streaming chat                    |


## Data flow

### Ingestion

1. User uploads PDF via `POST /api/v1/documents/upload`
2. File saved to `data/uploads/`, metadata in `data/documents.json`
3. `pypdf` extracts text per page
4. Text split with **recursive paragraph/sentence chunking** (~600 tokens, 15% overlap)
5. OpenAI `text-embedding-3-small` embeds chunks in batches
6. Vectors + metadata stored in ChromaDB (`data/chroma/`)

### Query (RAG)

1. User message → query embedding
2. Cosine similarity search in ChromaDB (optional filter by document IDs)
3. Top-K chunks assembled as context
4. OpenAI chat model answers with system prompt enforcing grounding
5. Response streamed via Server-Sent Events (SSE)

## Persistence


| Store                 | Purpose                                   |
| --------------------- | ----------------------------------------- |
| `data/uploads/`       | Original PDF files                        |
| `data/documents.json` | Document registry (status, metadata)      |
| `data/chroma/`        | Vector index (ChromaDB persistent client) |


## Configuration

All settings via environment variables (see `.env.example`). Loaded by `pydantic-settings` from `.env` at project root or `backend/`.

## Security notes (production checklist)

- Never commit `.env` or API keys
- Put API behind HTTPS reverse proxy (nginx, Traefik)
- Add authentication (API keys, OAuth) before public deployment
- Rate-limit upload and chat endpoints
- Consider separate OpenAI usage limits per tenant

## Scaling paths

- Replace in-memory session store with Redis
- Use managed vector DB (Pinecone, Weaviate, pgvector)
- Queue ingestion with Celery/RQ for large PDFs
- Multi-tenant document isolation with collection per user

