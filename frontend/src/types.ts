/**
 * Shared TypeScript types mirroring the FastAPI Pydantic schemas.
 *
 * Keeping these aligned with `backend/app/models/schemas.py` ensures the UI
 * and API stay in sync without a code generator (acceptable for this demo).
 */

/** Document indexing lifecycle returned by `/documents`. */
export type DocumentStatus = "pending" | "processing" | "ready" | "failed";

/** One PDF in the knowledge base sidebar. */
export interface DocumentInfo {
  id: string;
  filename: string;
  status: DocumentStatus;
  page_count: number | null;
  chunk_count: number;
  file_size_bytes: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

/** Vector retrieval hit shown in the sources panel. */
export interface SourceChunk {
  document_id: string;
  filename: string;
  page: number | null;
  excerpt: string;
  /** 0–1 relevance score derived from Chroma cosine distance. */
  score: number;
}

/** Logged-in user returned by `/auth/me`. */
export interface UserInfo {
  id: string;
  name: string;
  email: string;
  created_at: string;
}

/** Token totals for one assistant response. */
export interface TokenUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
}

/** Account-level usage summary. */
export interface UsageSummary {
  today: TokenUsage;
  monthly: TokenUsage;
  lifetime: TokenUsage;
}

/** Local chat bubble state (includes client-only `id` and `streaming` flag). */
export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceChunk[];
  usage?: TokenUsage;
  /** True while SSE tokens are still arriving. */
  streaming?: boolean;
}

/** Response from `GET /api/v1/health` for the status bar. */
export interface HealthStatus {
  status: string;
  app: string;
  openai_configured: boolean;
  documents_ready: number;
}
