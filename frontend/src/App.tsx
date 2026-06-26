/**
 * Root application shell: layout, global state, and API orchestration.
 *
 * State is colocated here (no Redux) because the demo has a single screen.
 * Child components are presentational; callbacks perform uploads, chat, and polling.
 */
import { AlertCircle, Brain } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  clearSession,
  deleteDocument,
  fetchDocuments,
  fetchHealth,
  fetchMe,
  fetchUsage,
  login as loginUser,
  logout as logoutUser,
  reindexDocument,
  signup as signupUser,
  streamChat,
  uploadDocument,
} from "./api/client";
import { AuthScreen } from "./components/AuthScreen";
import { ChatArea } from "./components/ChatArea";
import { DocumentSidebar } from "./components/DocumentSidebar";
import { SourcePanel } from "./components/SourcePanel";
import { UsagePopover } from "./components/UsagePopover";
import type {
  ChatMessage,
  DocumentInfo,
  SourceChunk,
  TokenUsage,
  UsageSummary,
  UserInfo,
} from "./types";

const AUTH_TOKEN_KEY = "mindtech-auth-token";

/** Stable React keys for chat messages created before server ids exist. */
function uid() {
  const browserCrypto = globalThis.crypto;

  if (typeof browserCrypto?.randomUUID === "function") {
    return browserCrypto.randomUUID();
  }

  if (typeof browserCrypto?.getRandomValues === "function") {
    const bytes = browserCrypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0"));
    return `${hex.slice(0, 4).join("")}-${hex.slice(4, 6).join("")}-${hex
      .slice(6, 8)
      .join("")}-${hex.slice(8, 10).join("")}-${hex.slice(10).join("")}`;
  }

  return `msg-${Date.now().toString(36)}-${Math.random()
    .toString(36)
    .slice(2)}`;
}

export default function App() {
  const [authToken, setAuthToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserInfo | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionTotalTokens, setSessionTotalTokens] = useState(0);
  const [usageSummary, setUsageSummary] = useState<UsageSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [deletingSelected, setDeletingSelected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [healthOk, setHealthOk] = useState<boolean | null>(null);
  const [openaiOk, setOpenaiOk] = useState(false);
  const [activeSources, setActiveSources] = useState<SourceChunk[]>([]);
  const [showSources, setShowSources] = useState(false);
  const [showUsage, setShowUsage] = useState(false);
  /** Aborts in-flight SSE when user clicks Stop. */
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const savedToken = localStorage.getItem(AUTH_TOKEN_KEY);
    if (!savedToken) {
      setAuthLoading(false);
      return;
    }

    setAuthToken(savedToken);
    fetchMe(savedToken)
      .then((profile) => setUser(profile))
      .catch(() => {
        localStorage.removeItem(AUTH_TOKEN_KEY);
        setAuthToken(null);
        setUser(null);
      })
      .finally(() => setAuthLoading(false));
  }, []);

  const loadUsage = useCallback(async (token: string) => {
    try {
      setUsageSummary(await fetchUsage(token));
    } catch {
      /* Usage display should not block chat. */
    }
  }, []);

  const loadDocuments = useCallback(async () => {
    try {
      const data = await fetchDocuments();
      setDocuments(data.documents);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load documents");
    }
  }, []);

  const checkHealth = useCallback(async () => {
    try {
      const h = await fetchHealth();
      setHealthOk(h.status === "ok");
      setOpenaiOk(h.openai_configured);
    } catch {
      setHealthOk(false);
      setOpenaiOk(false);
    }
  }, []);

  // Poll so sidebar reflects processing → ready without manual refresh.
  useEffect(() => {
    if (!authToken || !user) return;
    void checkHealth();
    void loadDocuments();
    void loadUsage(authToken);
    const interval = setInterval(() => {
      void loadDocuments();
      void checkHealth();
      void loadUsage(authToken);
    }, 8000);
    return () => clearInterval(interval);
  }, [authToken, checkHealth, loadDocuments, loadUsage, user]);

  const readyDocs = documents.filter((d) => d.status === "ready");
  const hasReadyDocs = readyDocs.length > 0;
  const filterActive = selectedIds.size > 0;
  const sessionUsage: TokenUsage = messages.reduce(
    (total, message) => ({
      input_tokens: total.input_tokens + (message.usage?.input_tokens ?? 0),
      output_tokens: total.output_tokens + (message.usage?.output_tokens ?? 0),
      total_tokens: total.total_tokens + (message.usage?.total_tokens ?? 0),
    }),
    {
      input_tokens: 0,
      output_tokens: 0,
      total_tokens: 0,
    }
  );

  const handleAuthSuccess = (token: string, profile: UserInfo) => {
    localStorage.setItem(AUTH_TOKEN_KEY, token);
    setAuthToken(token);
    setUser(profile);
    setAuthError(null);
    void loadUsage(token);
  };

  const handleLogin = async (email: string, password: string) => {
    setAuthLoading(true);
    setAuthError(null);
    try {
      const result = await loginUser({ email, password });
      handleAuthSuccess(result.token, result.user);
    } catch (e) {
      setAuthError(e instanceof Error ? e.message : "Login failed");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleSignup = async (name: string, email: string, password: string) => {
    setAuthLoading(true);
    setAuthError(null);
    try {
      const result = await signupUser({ name, email, password });
      handleAuthSuccess(result.token, result.user);
    } catch (e) {
      setAuthError(e instanceof Error ? e.message : "Signup failed");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = async () => {
    const token = authToken;
    if (token) {
      try {
        await logoutUser(token);
      } catch {
        /* Local logout still wins. */
      }
    }

    localStorage.removeItem(AUTH_TOKEN_KEY);
    setAuthToken(null);
    setUser(null);
    setUsageSummary(null);
    setSessionId(null);
    setSessionTotalTokens(0);
    setMessages([]);
    setActiveSources([]);
    setShowSources(false);
    setShowUsage(false);
  };

  const handleUpload = async (file: File) => {
    setUploading(true);
    setError(null);
    try {
      await uploadDocument(file);
      await loadDocuments();
      await checkHealth();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      setError(null);
      await deleteDocument(id);
      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
      await loadDocuments();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  };

  const handleDeleteSelected = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;

    setDeletingSelected(true);
    setError(null);
    try {
      const results = await Promise.allSettled(
        ids.map((id) => deleteDocument(id))
      );
      const deletedIds = new Set(
        ids.filter((_, index) => results[index].status === "fulfilled")
      );
      const failedCount = results.length - deletedIds.size;

      setSelectedIds((prev) => {
        const next = new Set(prev);
        for (const id of deletedIds) next.delete(id);
        return next;
      });

      await loadDocuments();

      if (failedCount > 0) {
        setError(
          `Deleted ${deletedIds.size} document${deletedIds.size === 1 ? "" : "s"}, but ${failedCount} failed.`
        );
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete selected failed");
    } finally {
      setDeletingSelected(false);
    }
  };

  const handleReindex = async (id: string) => {
    try {
      await reindexDocument(id);
      await loadDocuments();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Reindex failed");
    }
  };

  /**
   * Send user message: optimistically render user + empty assistant bubble,
   * then append tokens from SSE until done.
   */
  const handleSend = async (text: string) => {
    if (!authToken) {
      setError("Login required.");
      return;
    }

    setError(null);
    setLoading(true);
    const tokenForRequest = authToken;

    const userMsg: ChatMessage = {
      id: uid(),
      role: "user",
      content: text,
    };
    const assistantId = uid();
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      streaming: true,
      sources: [],
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);

    const controller = new AbortController();
    abortRef.current = controller;

    // null documentIds = backend searches all ready PDFs.
    const docIds = filterActive ? Array.from(selectedIds) : null;

    try {
      await streamChat({
        message: text,
        sessionId,
        documentIds: docIds,
        authToken: tokenForRequest,
        signal: controller.signal,
        onMeta: (sid, sources) => {
          setSessionId(sid);
          setActiveSources(sources);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, sources } : m
            )
          );
        },
        onToken: (token) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? { ...m, content: m.content + token }
                : m
            )
          );
        },
        onDone: (sid, usage, totalTokens) => {
          setSessionId(sid);
          setSessionTotalTokens(totalTokens);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, streaming: false, usage: usage ?? undefined } : m
            )
          );
          void loadUsage(tokenForRequest);
        },
        onError: (e) => setError(e.message),
      });
    } catch (e) {
      if ((e as Error).name !== "AbortError") {
        setError(e instanceof Error ? e.message : "Chat failed");
        setMessages((prev) => prev.filter((m) => m.id !== assistantId));
      }
    } finally {
      setLoading(false);
      abortRef.current = null;
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId ? { ...m, streaming: false } : m
        )
      );
    }
  };

  const handleStop = () => {
    abortRef.current?.abort();
    setLoading(false);
  };

  const handleNewChat = async () => {
    if (sessionId) {
      try {
        if (authToken) await clearSession(sessionId, authToken);
      } catch {
        /* ignore */
      }
    }
    setSessionId(null);
    setSessionTotalTokens(0);
    setMessages([]);
    setActiveSources([]);
    setShowSources(false);
    setShowUsage(false);
  };

  if (authLoading && authToken && !user) {
    return (
      <div className="h-screen flex items-center justify-center bg-surface text-slate-400">
        Loading...
      </div>
    );
  }

  if (!user || !authToken) {
    return (
      <AuthScreen
        loading={authLoading}
        error={authError}
        onLogin={(email, password) => void handleLogin(email, password)}
        onSignup={(name, email, password) =>
          void handleSignup(name, email, password)
        }
      />
    );
  }

  return (
    <div className="h-screen flex flex-col">
      <nav className="shrink-0 flex items-center justify-between px-6 py-3 border-b border-border-subtle bg-surface-elevated/80 backdrop-blur z-10">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-accent to-indigo-600 flex items-center justify-center shadow-glow">
            <Brain className="w-5 h-5 text-white" />
          </div>
          <div>
            <span className="font-display font-bold text-lg text-white tracking-tight">
              MindTech RAG
            </span>
            <span className="hidden sm:inline text-xs text-slate-500 ml-2">
              Production PDF Intelligence
            </span>
          </div>
        </div>
        <div className="flex items-center gap-4 text-xs">
          <span className="hidden md:inline text-slate-400">{user.name}</span>
          <span
            className={`flex items-center gap-1.5 ${
              healthOk ? "text-emerald-400" : "text-amber-400"
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                healthOk ? "bg-emerald-400" : "bg-amber-400 animate-pulse"
              }`}
            />
            API {healthOk ? "online" : "offline"}
          </span>
          <span className={openaiOk ? "text-emerald-400" : "text-red-400"}>
            OpenAI {openaiOk ? "configured" : "not configured"}
          </span>
          <UsagePopover
            open={showUsage}
            sessionUsage={sessionUsage}
            usageSummary={usageSummary}
            onToggle={() => setShowUsage((open) => !open)}
          />
          <button type="button" className="btn-ghost text-xs" onClick={handleLogout}>
            Logout
          </button>
        </div>
      </nav>

      {error && (
        <div className="mx-4 mt-3 flex items-center gap-2 px-4 py-2 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-sm animate-fade-in">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span className="flex-1">{error}</span>
          <button
            type="button"
            className="text-red-400 hover:text-red-200"
            onClick={() => setError(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      {!openaiOk && healthOk && (
        <div className="mx-4 mt-3 px-4 py-2 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-sm">
          Set <code className="text-amber-100">OPENAI_API_KEY</code> in your{" "}
          <code className="text-amber-100">.env</code> file and restart the backend.
        </div>
      )}

      <div className="flex flex-1 min-h-0">
        <DocumentSidebar
          documents={documents}
          selectedIds={selectedIds}
          onToggleSelect={(id) =>
            setSelectedIds((prev) => {
              const next = new Set(prev);
              if (next.has(id)) next.delete(id);
              else next.add(id);
              return next;
            })
          }
          onSelectAll={() =>
            setSelectedIds(new Set(readyDocs.map((d) => d.id)))
          }
          onClearSelection={() => setSelectedIds(new Set())}
          onUpload={handleUpload}
          onDelete={handleDelete}
          onDeleteSelected={handleDeleteSelected}
          onReindex={handleReindex}
          uploading={uploading}
          deletingSelected={deletingSelected}
        />
        <main className="flex flex-1 min-w-0">
          <ChatArea
            messages={messages}
            loading={loading}
            onSend={(t) => void handleSend(t)}
            onStop={handleStop}
            onNewChat={() => void handleNewChat()}
            onShowSources={() => setShowSources(true)}
            hasReadyDocs={hasReadyDocs}
            filterActive={filterActive}
            sessionTotalTokens={sessionTotalTokens}
          />
          {showSources && activeSources.length > 0 && (
            <SourcePanel
              sources={activeSources}
              onClose={() => setShowSources(false)}
            />
          )}
        </main>
        {activeSources.length > 0 && !showSources && (
          <button
            type="button"
            className="fixed right-6 bottom-24 btn-primary shadow-glow z-20"
            onClick={() => setShowSources(true)}
          >
            Sources ({activeSources.length})
          </button>
        )}
      </div>
    </div>
  );
}
