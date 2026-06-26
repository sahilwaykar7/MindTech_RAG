/**
 * HTTP client for the MindTech RAG FastAPI backend.
 *
 * All paths are relative to `/api/v1` so Vite (dev) or nginx (prod) can proxy
 * to the Python server. Streaming chat parses Server-Sent Events manually because
 * the Fetch API does not expose EventSource-style parsing for POST streams.
 */
import type {
  DocumentInfo,
  HealthStatus,
  SourceChunk,
  TokenUsage,
  UsageSummary,
  UserInfo,
} from "../types";

const API_BASE = "/api/v1";

function authHeaders(token: string): HeadersInit {
  return { Authorization: `Bearer ${token}` };
}

/**
 * Normalize error responses: FastAPI returns `{ detail: string | object }`.
 */
async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail =
      typeof body.detail === "string"
        ? body.detail
        : JSON.stringify(body.detail ?? res.statusText);
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

/** Poll backend readiness for the navbar indicators. */
export async function fetchHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/health`);
  return handleResponse<HealthStatus>(res);
}

export async function signup(input: {
  name: string;
  email: string;
  password: string;
}): Promise<{ token: string; user: UserInfo }> {
  const res = await fetch(`${API_BASE}/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  return handleResponse(res);
}

export async function login(input: {
  email: string;
  password: string;
}): Promise<{ token: string; user: UserInfo }> {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  return handleResponse(res);
}

export async function fetchMe(token: string): Promise<UserInfo> {
  const res = await fetch(`${API_BASE}/auth/me`, {
    headers: authHeaders(token),
  });
  return handleResponse<UserInfo>(res);
}

export async function logout(token: string): Promise<void> {
  await fetch(`${API_BASE}/auth/logout`, {
    method: "POST",
    headers: authHeaders(token),
  });
}

export async function fetchUsage(token: string): Promise<UsageSummary> {
  const res = await fetch(`${API_BASE}/auth/usage`, {
    headers: authHeaders(token),
  });
  return handleResponse<UsageSummary>(res);
}

/** Load all documents for the sidebar (refreshed on interval from App). */
export async function fetchDocuments(): Promise<{
  documents: DocumentInfo[];
  total: number;
}> {
  const res = await fetch(`${API_BASE}/documents`);
  return handleResponse(res);
}

/** Upload PDF; backend runs full ingest synchronously before responding. */
export async function uploadDocument(file: File): Promise<DocumentInfo> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/documents/upload`, {
    method: "POST",
    body: form,
  });
  const data = await handleResponse<{ document: DocumentInfo }>(res);
  return data.document;
}

export async function deleteDocument(id: string): Promise<void> {
  const res = await fetch(`${API_BASE}/documents/${id}`, { method: "DELETE" });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? "Delete failed");
  }
}

/** Re-run chunking + embedding after settings change or failed ingest. */
export async function reindexDocument(id: string): Promise<DocumentInfo> {
  const res = await fetch(`${API_BASE}/documents/${id}/reindex`, {
    method: "POST",
  });
  return handleResponse<DocumentInfo>(res);
}

/** Callbacks invoked as SSE frames arrive from `/chat/stream`. */
export interface StreamChatOptions {
  message: string;
  sessionId: string | null;
  /** When non-null and non-empty, restricts vector search to these PDFs. */
  documentIds: string[] | null;
  authToken: string;
  onMeta: (sessionId: string, sources: SourceChunk[]) => void;
  onToken: (token: string) => void;
  onDone: (
    sessionId: string,
    usage: TokenUsage | null,
    sessionTotalTokens: number
  ) => void;
  onError: (error: Error) => void;
  /** Passed to fetch so Stop can abort the stream. */
  signal?: AbortSignal;
}

/**
 * Stream assistant reply via POST + SSE (not EventSource, which is GET-only).
 *
 * Parses `event:` / `data:` pairs separated by blank lines per the SSE spec.
 */
export async function streamChat(options: StreamChatOptions): Promise<void> {
  const res = await fetch(`${API_BASE}/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(options.authToken),
    },
    body: JSON.stringify({
      message: options.message,
      session_id: options.sessionId,
      document_ids:
        options.documentIds && options.documentIds.length > 0
          ? options.documentIds
          : null,
      stream: true,
    }),
    signal: options.signal,
  });

  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `Chat failed (${res.status})`);
  }

  const reader = res.body?.getReader();
  if (!reader) throw new Error("No response stream");

  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    // SSE events are delimited by double newlines; keep incomplete tail in buffer.
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";

    for (const part of parts) {
      const lines = part.split("\n");
      let event = "message";
      let data = "";
      for (const line of lines) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:")) data = line.slice(5).trim();
      }
      if (!data) continue;

      try {
        const parsed = JSON.parse(data);
        if (event === "meta") {
          options.onMeta(parsed.session_id, parsed.sources ?? []);
        } else if (event === "token") {
          options.onToken(parsed.token);
        } else if (event === "done") {
          options.onDone(
            parsed.session_id,
            parsed.usage ?? null,
            parsed.session_total_tokens ?? 0
          );
        }
      } catch {
        // Skip malformed frames instead of breaking the whole stream.
      }
    }
  }
}

/** Tell backend to drop in-memory history for this session (New conversation). */
export async function clearSession(sessionId: string, token: string): Promise<void> {
  await fetch(`${API_BASE}/chat/sessions/${sessionId}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
}
