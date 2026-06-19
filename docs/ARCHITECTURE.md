# MindTech RAG Architecture

## Overview

MindTech RAG is a local Retrieval-Augmented Generation application for uploading text-based PDF files and chatting with them through a React UI. The backend indexes PDFs with OpenAI embeddings and ChromaDB, retrieves relevant chunks for each question, optionally reranks them, and asks an OpenAI chat model to answer only from the retrieved context.

The current system includes:

- FastAPI backend with versioned routes under `/api/v1`
- React, TypeScript, Vite, and Tailwind frontend
- PDF upload, reindex, single delete, and selected bulk delete UI
- JSON document registry and local PDF storage
- Persistent ChromaDB vector store
- OpenAI embedding and chat calls
- Optional query rewriting for follow-up questions
- In-memory summary-buffer chat memory
- Server-Sent Events streaming for chat responses
- Source citations returned to the UI

## High-Level System

```text
Browser UI (React + Vite)
  |
  | REST JSON
  | - health
  | - documents
  | - upload/reindex/delete
  |
  | POST + SSE
  | - streaming chat
  v
FastAPI Backend
  |
  | API layer
  | - app/api/routes/health.py
  | - app/api/routes/documents.py
  | - app/api/routes/chat.py
  |
  | Service layer
  | - ingestion_service.py
  | - document_registry.py
  | - pdf_loader.py
  | - chunking.py
  | - embedding_service.py
  | - vector_store.py
  | - reranker_service.py
  | - chat_memory.py
  | - query_rewriter.py
  | - rag_service.py
  v
Local Persistence + External APIs
  |
  | data/documents.json
  | data/uploads/
  | data/chroma/
  | OpenAI API
```

## Visual Flow Charts

These diagrams show the same architecture as simple flows. They are written in Mermaid, so they render visually in Markdown viewers that support Mermaid.

### Full Application Flow

```mermaid
flowchart TD
    User["User in browser"] --> Frontend["React UI"]
    Frontend --> API["FastAPI API layer"]

    API --> Documents["Documents routes"]
    API --> Chat["Chat routes"]
    API --> Health["Health route"]

    Documents --> Ingestion["IngestionService"]
    Documents --> Registry["DocumentRegistry"]

    Ingestion --> PDF["PDF loader"]
    PDF --> Chunking["Chunking service"]
    Chunking --> Embeddings["OpenAI embeddings"]
    Embeddings --> VectorStore["ChromaDB vector store"]
    Registry --> DocumentsJson["data/documents.json"]
    Ingestion --> Uploads["data/uploads"]

    Chat --> RAG["RAGService"]
    RAG --> Memory["SummaryBufferMemory"]
    RAG --> Rewriter["QueryRewriter"]
    RAG --> VectorStore
    RAG --> Reranker["RerankerService"]
    Reranker --> Context["Source-labeled context"]
    Context --> OpenAIChat["OpenAI chat model"]
    OpenAIChat --> Stream["SSE token stream"]
    Stream --> Frontend

    Health --> Registry
```



### PDF Upload And Indexing Flow

```mermaid
flowchart TD
    A["Drop or choose PDF in sidebar"] --> B["POST /api/v1/documents/upload"]
    B --> C["Validate file type, size, and content"]
    C --> D["Create pending registry row"]
    D --> E["Save PDF in data/uploads"]
    E --> F["Mark document processing"]
    F --> G["Extract page text with pypdf"]
    G --> H["Create token-based chunks"]
    H --> I["Embed chunks with OpenAI"]
    I --> J["Delete stale vectors for document"]
    J --> K["Store vectors and metadata in ChromaDB"]
    K --> L["Count stored chunks"]
    L --> M["Mark document ready"]

    C -->|invalid upload| X["Return 400"]
    G -->|failure| Y["Mark failed and store error_message"]
    I -->|failure| Y
    K -->|failure| Y
```



### Chat Question Flow

```mermaid
flowchart TD
    A["User sends question"] --> B["Frontend POST /api/v1/chat/stream"]
    B --> C["RAGService receives ChatRequest"]
    C --> D["Resolve ready document IDs"]
    D --> E{"Selected PDFs?"}
    E -->|yes| F["Search only selected ready PDFs"]
    E -->|no| G["Search all ready PDFs"]
    F --> H["Build search query"]
    G --> H
    H --> I{"Follow-up question?"}
    I -->|yes| J["Rewrite query with memory"]
    I -->|no| K["Use original question"]
    J --> L["Embed retrieval query"]
    K --> L
    L --> M["Retrieve top K chunks from Chroma"]
    M --> N["Rerank chunks with CrossEncoder"]
    N --> O["Build source-labeled context"]
    O --> P["Add memory messages"]
    P --> Q["Call OpenAI chat model"]
    Q --> R["Stream meta, token, done events"]
    R --> S["Frontend updates assistant message"]
    S --> T["Save completed turn to memory"]

    N -->|reranker error| U["Fallback to vector result order"]
    U --> O
```



### Frontend State Flow

```mermaid
flowchart LR
    App["App.tsx state"] --> Docs["documents"]
    App --> Selected["selectedIds"]
    App --> Messages["messages"]
    App --> Session["sessionId"]
    App --> Sources["activeSources"]
    App --> Health["healthOk/openaiOk"]

    Docs --> Sidebar["DocumentSidebar"]
    Selected --> Sidebar
    Sidebar --> Upload["Upload PDF"]
    Sidebar --> Reindex["Reindex document"]
    Sidebar --> DeleteOne["Delete one document"]
    Sidebar --> DeleteMany["Delete selected documents"]

    Messages --> ChatArea["ChatArea"]
    Session --> ChatArea
    ChatArea --> StreamChat["streamChat()"]
    StreamChat --> Messages
    StreamChat --> Sources
    Sources --> SourcePanel["SourcePanel"]
```



### Persistence Flow

```mermaid
flowchart TD
    Registry["DocumentRegistry"] --> Json["backend/data/documents.json"]
    Ingestion["IngestionService"] --> Uploads["backend/data/uploads"]
    VectorStore["VectorStore"] --> Chroma["backend/data/chroma"]
    Memory["SummaryBufferMemory"] --> RAM["Process memory only"]
    Logging["setup_logging"] --> Logs["logs/backend.log and logs/backend-error.log"]

    Json --> Health["/api/v1/health ready count"]
    Json --> DocumentList["/api/v1/documents"]
    Chroma --> Retrieval["RAG vector retrieval"]
    RAM --> Followups["Follow-up resolution"]
```



## Repository Layout

```text
mind_tech_RAG/
  backend/
    app/
      api/
        deps.py
        router.py
        routes/
          chat.py
          documents.py
          health.py
      core/
        config.py
        logging.py
      models/
        schemas.py
      services/
        chat_memory.py
        chunking.py
        document_registry.py
        embedding_service.py
        ingestion_service.py
        pdf_loader.py
        query_rewriter.py
        rag_service.py
        reranker_service.py
        token_service.py
        vector_store.py
      main.py
    data/
      documents.json
      uploads/
      chroma/
    requirements.txt
  frontend/
    src/
      api/client.ts
      App.tsx
      components/
      types.ts
  docs/
    ARCHITECTURE.md
```

## Backend Application

The backend entry point is `backend/app/main.py`.

Startup responsibilities:

- Load settings from `.env` or `../.env`
- Configure logging through `app/core/logging.py`
- Create `data/`, `data/uploads/`, and `data/chroma/`
- Register CORS origins for local Vite and Docker UI origins
- Mount `api_router` under `settings.api_prefix`, currently `/api/v1`

The module-level app object supports:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Configuration

Settings live in `backend/app/core/config.py` and are loaded with `pydantic-settings`.


| Setting                    | Default                  | Purpose                                          |
| -------------------------- | ------------------------ | ------------------------------------------------ |
| `app_name`                 | `MindTech RAG`           | API title and health response name               |
| `debug`                    | `False`                  | Enables debug-level application logging          |
| `api_prefix`               | `/api/v1`                | Prefix for all API routes                        |
| `openai_api_key`           | empty                    | Required for upload, reindex, and chat           |
| `openai_chat_model`        | `gpt-4o-mini`            | Main answer generation model                     |
| `openai_embedding_model`   | `text-embedding-3-small` | Embedding model for chunks and queries           |
| `query_rewrite_model`      | `gpt-4o-mini`            | Model used by the query rewriter                 |
| `enable_query_rewrite`     | `True`                   | Enables follow-up question rewriting             |
| `chunk_size_tokens`        | `400`                    | Target chunk size                                |
| `chunk_overlap_ratio`      | `0.15`                   | Chunk overlap ratio                              |
| `chunk_encoding`           | `cl100k_base`            | Tokenizer for chunk sizing                       |
| `retrieval_top_k`          | `10`                     | Number of vector hits retrieved before reranking |
| `rerank_top_k`             | `7`                      | Number of chunks kept after reranking            |
| `max_context_tokens`       | `2000`                   | Reserved config for context limits               |
| `max_output_tokens`        | `500`                    | Max answer tokens from OpenAI                    |
| `temperature`              | `0.3`                    | Chat completion temperature                      |
| `max_history`              | `5`                      | Legacy history setting                           |
| `reranker_max_query_chars` | `500`                    | Query truncation before cross-encoder reranking  |
| `memory_max_summary_chars` | `3500`                   | Max stored memory summary length                 |
| `data_dir`                 | `data`                   | Local backend data root                          |
| `upload_dir`               | `data/uploads`           | Stored PDF files                                 |
| `chroma_dir`               | `data/chroma`            | Persistent ChromaDB storage                      |
| `max_upload_mb`            | `50`                     | Upload size limit                                |


## API Layer

Routes are registered in `backend/app/api/router.py`.

### Health

```http
GET /api/v1/health
```

Returns API status, app name, OpenAI configuration status, and ready document count.

Example response:

```json
{
  "status": "ok",
  "app": "MindTech RAG",
  "openai_configured": true,
  "documents_ready": 1
}
```

### Documents

```http
GET    /api/v1/documents
GET    /api/v1/documents/{document_id}
POST   /api/v1/documents/upload
POST   /api/v1/documents/{document_id}/reindex
DELETE /api/v1/documents/{document_id}
```

Upload and reindex require a configured OpenAI API key because they generate embeddings. Delete removes vectors from ChromaDB, removes the registry entry, and deletes the uploaded PDF file.

The frontend bulk delete button loops over the selected document IDs and calls the existing single-document delete endpoint for each one.

### Chat

```http
POST   /api/v1/chat
POST   /api/v1/chat/stream
DELETE /api/v1/chat/sessions/{session_id}
```

`POST /chat` returns a complete JSON response. The frontend primarily uses `POST /chat/stream`, which returns `text/event-stream`.

SSE event order:

```text
meta   -> session_id and sources
token  -> incremental assistant text
token
done   -> final session_id
```

## Dependency Injection

`backend/app/api/deps.py` uses `@lru_cache` to create process-level singletons:

- `Settings`
- `DocumentRegistry`
- `VectorStore`
- `EmbeddingService`
- `IngestionService`
- `RerankerService`
- `SummaryBufferMemory`
- `QueryRewriter`
- `RAGService`

This avoids rebuilding the Chroma client, OpenAI clients, memory store, and model wrappers on every request.

## Document Ingestion Pipeline

Upload flow:

```text
PDF upload
  -> validate extension, size, and non-empty content
  -> create pending registry record
  -> save PDF under data/uploads/
  -> mark document processing
  -> extract page text with pypdf
  -> chunk text with token-aware overlap
  -> clear stale vectors for this document
  -> embed chunks in batches of 64
  -> store vectors and metadata in ChromaDB
  -> count vectors
  -> mark document ready
```

If ingestion fails:

- Partial vectors for the document are deleted.
- The registry row is kept.
- Status is set to `failed`.
- `error_message` stores the exception message.

Reindex flow:

```text
existing document id
  -> find registry row
  -> locate stored PDF
  -> mark processing
  -> repeat extract/chunk/embed/store
  -> mark ready or failed
```

## Document Registry

`DocumentRegistry` is a JSON-backed metadata store in `backend/app/services/document_registry.py`.

Storage file:

```text
backend/data/documents.json
```

Each document stores:

```json
{
  "id": "uuid",
  "filename": "paper.pdf",
  "status": "pending | processing | ready | failed",
  "page_count": 29,
  "chunk_count": 64,
  "file_size_bytes": 1580141,
  "error_message": null,
  "created_at": "2026-06-19T06:19:44.824075Z",
  "updated_at": "2026-06-19T06:19:50.059619Z"
}
```

The registry is simple and local. It is suitable for a demo or single-user local setup, but a production deployment should use a database and file-locking or transactional updates.

## PDF Loading and Chunking

`pdf_loader.py` extracts text page-by-page from text-based PDFs. Scanned PDFs without OCR will not produce useful text.

`chunking.py` creates token-sized chunks using:

- `chunk_size_tokens`
- `chunk_overlap_tokens`, derived from `chunk_overlap_ratio`
- `chunk_encoding`

Chunk metadata includes:

- page number
- chunk index
- source title

## Embeddings and Vector Store

`EmbeddingService` wraps OpenAI embeddings.

`VectorStore` wraps a persistent ChromaDB client:

```text
backend/data/chroma/
```

Collection:

```text
mindtech_documents
```

Chroma collection metadata sets cosine space:

```json
{
  "hnsw:space": "cosine"
}
```

Stored vector metadata:

```json
{
  "document_id": "uuid",
  "filename": "paper.pdf",
  "page": 5,
  "chunk_index": 12,
  "source_title": "paper.pdf"
}
```

Query results convert Chroma cosine distance into an approximate UI relevance score:

```text
score = max(0.0, 1.0 - distance)
```

## Retrieval and Answer Generation

`RAGService` coordinates chat requests.

Current retrieval flow:

```text
user question
  -> choose ready document IDs
  -> intersect with selected document IDs if provided
  -> build search query
  -> embed search query
  -> retrieve retrieval_top_k chunks from Chroma
  -> rerank with CrossEncoder
  -> fall back to vector order if reranker fails
  -> build source-labeled context
  -> add memory messages
  -> call OpenAI chat model
  -> save completed turn to memory
```

When no document is selected, chat searches all ready PDFs. When the UI has selected document IDs, the backend filters retrieval to the intersection of selected IDs and ready documents.

## Query Rewriting

`QueryRewriter` handles follow-up questions. It detects common reference terms such as:

```text
it, its, they, them, their, this, that, those, these, former, latter
```

If query rewriting is enabled and the question looks like a follow-up, the service asks the configured rewrite model to produce a standalone retrieval query from:

- conversation summary
- recent messages
- current question

If rewriting fails, `RAGService` falls back to `SummaryBufferMemory.build_retrieval_query()`.

## Conversational Memory

`SummaryBufferMemory` is an in-memory store keyed by `session_id`.

It keeps:

- a compact summary of older conversation state
- the most recent messages

Defaults from dependency wiring:


| Parameter                  | Value                               |
| -------------------------- | ----------------------------------- |
| `recent_messages`          | `4`                                 |
| `summarize_after_messages` | `8`                                 |
| `summary_max_tokens`       | `300`                               |
| `max_summary_chars`        | `settings.memory_max_summary_chars` |


The memory summary is included only for resolving references. The prompt explicitly tells the model not to treat memory as a factual source; factual answers must come from retrieved PDF context.

Memory is process-local. Restarting the backend clears sessions.

## Reranking

`RerankerService` uses `sentence-transformers` `CrossEncoder`.

Default model:

```text
BAAI/bge-reranker-base
```

Important implementation details:

- Device is currently forced to CPU.
- The query is truncated to `reranker_max_query_chars`.
- The CrossEncoder is loaded with `local_files_only=True`.
- If reranking raises an exception, RAG falls back to the top vector results.

Because `local_files_only=True` is enabled, the reranker model must already exist in the local Hugging Face cache. If it is missing, chat can still continue because the reranker exception is caught in `RAGService`.

## Prompting and Sources

Context is injected as a system message in this form:

```text
[Source 1] (From: 'title or filename', page 5, relevance=0.82)
chunk text...
```

The assistant system prompt requires:

- grounded answers only
- no outside knowledge
- citations after claims
- concise answers
- neutral wording
- conflict highlighting when retrieved sources disagree
- the exact fallback answer when context is insufficient

Fallback answer:

```text
I don't have enough information to answer this based on the provided documents.
```

## Frontend Architecture

The frontend is a single-screen React app.

Main files:

- `frontend/src/App.tsx`: global state, API orchestration, polling, chat streaming
- `frontend/src/api/client.ts`: REST and SSE client functions
- `frontend/src/components/DocumentSidebar.tsx`: upload, document list, selection, reindex, delete
- `frontend/src/components/ChatArea.tsx`: chat transcript, prompt input, stop/new chat controls
- `frontend/src/components/ChatMessage.tsx`: markdown rendering for chat messages
- `frontend/src/components/SourcePanel.tsx`: retrieved source display
- `frontend/src/components/StatusBadge.tsx`: document status badges
- `frontend/src/types.ts`: TypeScript types matching backend schemas

Frontend state in `App.tsx` includes:

- documents
- selected document IDs
- chat messages
- session ID
- loading/uploading/deleting state
- API and OpenAI health
- active source chunks
- source panel visibility

Polling:

```text
every 8000 ms:
  -> fetch documents
  -> fetch health
```

This keeps processing status and health indicators current without manual refresh.

## Frontend Document Controls

The Knowledge Base sidebar supports:

- drag-and-drop PDF upload
- multiple file upload
- ready document selection for scoped chat
- `Select all ready`
- `Clear (n)`
- `Delete (n)` for one or many selected documents
- row-level reindex
- row-level delete

Selection affects retrieval only. It does not create collections or alter the vector store. A selected ID list is sent as `document_ids`; an empty selection sends `null`, meaning search all ready documents.

Bulk delete is implemented in the frontend by calling `DELETE /api/v1/documents/{id}` for each selected ID and refreshing the document list once.

## Streaming Chat Client

The frontend uses `fetch()` with a POST request to `/api/v1/chat/stream`.

The response body is parsed manually as SSE frames:

```text
event: meta
data: {"session_id": "...", "sources": [...]}

event: token
data: {"token": "..."}

event: done
data: {"session_id": "..."}
```

The Stop button aborts the request with `AbortController`.

## Persistence


| Data                           | Location                                     |
| ------------------------------ | -------------------------------------------- |
| Document registry              | `backend/data/documents.json`                |
| Uploaded PDFs                  | `backend/data/uploads/`                      |
| Chroma vectors and SQLite data | `backend/data/chroma/`                       |
| Backend logs                   | `logs/backend.log`, `logs/backend-error.log` |
| Chat memory                    | In process memory only                       |


Operational note: if `data/documents.json` becomes invalid JSON, endpoints that read the document registry, such as `/health` and `/documents`, will fail with a JSON decode error. Keep the registry as a single valid JSON object.

## Logging

`setup_logging()` configures:

- console logs to stdout
- `logs/backend.log` with daily rotation
- `logs/backend-error.log` for warnings and errors
- 30 retained daily backups

The application quiets noisy `httpx` and `chromadb` loggers to warning level.

## Error Handling

Common backend behavior:

- Missing or placeholder OpenAI key returns `503` for upload, reindex, and chat.
- Invalid upload type, empty upload, or oversized upload returns `400`.
- Missing document IDs return `404`.
- Upload or reindex failures mark the document as `failed`.
- Reranker failure logs a warning and falls back to vector retrieval.

Common frontend behavior:

- API errors are shown in a dismissible error banner.
- Uploading, streaming, and selected deletion have visible loading states.
- Failed bulk deletes leave failed IDs selected and report how many failed.

## Security Notes

This project is currently structured for local/demo use. Before public deployment:

- Add authentication and authorization.
- Move the JSON registry to a transactional database.
- Add server-side file locking or database transactions.
- Add rate limits for upload and chat endpoints.
- Add tenant or user isolation to document storage and vector metadata.
- Enforce stricter PDF validation and malware scanning.
- Put the app behind HTTPS.
- Monitor OpenAI usage and cost.
- Treat logs as sensitive if prompts or document names can contain private data.

## Scalability Roadmap

Short term:

- Background ingestion jobs
- Better upload progress reporting
- Database-backed document registry
- Redis-backed session memory

Mid term:

- Hybrid retrieval with BM25 and vectors
- Query/result caching
- User accounts and per-user document namespaces
- Async batch ingestion

Long term:

- pgvector, Pinecone, Weaviate, or managed Chroma deployment
- Distributed ingestion workers
- Multi-tenant authorization model
- Observability stack with metrics, traces, and dashboards

## Current Verification Commands

Backend syntax and import checks:

```powershell
cd backend
venv\Scripts\python.exe -m compileall app
venv\Scripts\python.exe -c "import app.main; print('backend import ok')"
```

Backend health check when the server is running:

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/v1/health
```

Frontend production build:

```powershell
cd frontend
npm.cmd run build
```

Known tooling note:

- `frontend/package.json` contains a `lint` script, but ESLint is not currently installed in `devDependencies`. Running `npm run lint` will fail until ESLint is added and configured.

## Technology Stack

Backend:

- FastAPI
- Pydantic and pydantic-settings
- OpenAI Python SDK
- ChromaDB
- pypdf
- tiktoken
- sentence-transformers

Frontend:

- React
- TypeScript
- Vite
- Tailwind CSS
- lucide-react
- react-markdown
- remark-gfm

Storage:

- Local JSON registry
- Local PDF files
- Persistent ChromaDB

