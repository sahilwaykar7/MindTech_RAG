# MindTech RAG

Production-ready **Retrieval-Augmented Generation (RAG)** application for conversing with your **text-based PDF** documents using **OpenAI**.

![Architecture](docs/ARCHITECTURE.md)

## Features

- PDF upload with drag-and-drop
- Automatic text extraction, chunking, and vector indexing
- Streaming chat with markdown answers
- Source citations with relevance scores
- Filter chat to specific documents
- Persistent vector store (ChromaDB)
- Interactive React UI
- Docker deployment ready

## Project structure

```
mind_tech_RAG/
├── backend/                 # FastAPI application
│   ├── app/
│   │   ├── api/             # Routes & dependencies
│   │   ├── core/            # Config & logging
│   │   ├── models/          # Pydantic schemas
│   │   ├── services/        # RAG, ingestion, vectors
│   │   └── main.py
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/                # React + Vite + Tailwind UI
│   ├── src/
│   └── Dockerfile
├── docs/
│   └── ARCHITECTURE.md
├── docker-compose.yml
├── .env.example
└── README.md
```

## Quick start (local)

### 1. Configure OpenAI

Copy the example env file and add your API key:

```bash
cp .env.example .env
```

Edit `.env`:

```
OPENAI_API_KEY=sk-your-actual-openai-key
```

### 2. Backend

```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
# source venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs

### 3. Frontend

In a new terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

### 4. Use the app

1. Upload one or more **text-based** PDFs (not scanned images without OCR).
2. Wait until status shows **Ready**.
3. Ask questions in the chat panel.

## Docker

```bash
cp .env.example .env
# Set OPENAI_API_KEY in .env

docker compose up --build
```

- UI: http://localhost:3000
- API: http://localhost:8000

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/health` | Health & config status |
| GET | `/api/v1/documents` | List documents |
| POST | `/api/v1/documents/upload` | Upload & index PDF |
| DELETE | `/api/v1/documents/{id}` | Delete document |
| POST | `/api/v1/chat/stream` | Streaming chat (SSE) |
| POST | `/api/v1/chat` | Non-streaming chat |

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | — | **Required** — OpenAI API key |
| `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | Chat model |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model |
| `CHUNK_SIZE_TOKENS` | `600` | Target tokens per chunk (recursive splitting) |
| `CHUNK_OVERLAP_RATIO` | `0.15` | Overlap between chunks (15% of chunk size) |
| `CHUNK_ENCODING` | `cl100k_base` | Tokenizer for chunk sizing (OpenAI embeddings) |
| `RETRIEVAL_TOP_K` | `6` | Chunks retrieved per query |
| `MAX_UPLOAD_MB` | `50` | Max PDF upload size |

## Requirements

- Python 3.11+
- Node.js 20+
- OpenAI API key with access to chat + embedding models

## License

MIT — use freely for your projects.
