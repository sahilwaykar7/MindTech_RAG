/**
 * Main chat column: message list, suggested prompts, and composer.
 *
 * Auto-scrolls to the latest message; Enter sends, Shift+Enter could be added for newline.
 */
import { MessageSquare, Send, Sparkles, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ChatMessage } from "../types";
import { ChatMessageBubble } from "./ChatMessage";

const SUGGESTIONS = [
  "Summarize the main topics in my documents",
  "What are the key recommendations?",
  "List important definitions and terms",
  "Compare sections mentioned across the PDFs",
];

interface Props {
  messages: ChatMessage[];
  loading: boolean;
  onSend: (text: string) => void;
  onStop: () => void;
  onNewChat: () => void;
  onShowSources?: () => void;
  hasReadyDocs: boolean;
  filterActive: boolean;
  sessionTotalTokens: number;
}

export function ChatArea({
  messages,
  loading,
  onSend,
  onStop,
  onNewChat,
  onShowSources,
  hasReadyDocs,
  filterActive,
  sessionTotalTokens,
}: Props) {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const submit = () => {
    const text = input.trim();
    if (!text || loading || !hasReadyDocs) return;
    onSend(text);
    setInput("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  return (
    <div className="flex flex-col flex-1 min-w-0 h-full">
      <header className="flex items-center justify-between px-6 py-4 border-b border-border-subtle shrink-0">
        <div>
          <h1 className="font-display font-semibold text-xl text-white flex items-center gap-2">
            <MessageSquare className="w-5 h-5 text-accent" />
            Chat with your PDFs
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {filterActive
              ? "Searching selected documents only"
              : "Searching all indexed documents"}
            {sessionTotalTokens > 0 && (
              <span className="ml-2 text-slate-400">
                Session tokens: {sessionTotalTokens.toLocaleString()}
              </span>
            )}
          </p>
        </div>
        <button type="button" className="btn-ghost text-sm" onClick={onNewChat}>
          New conversation
        </button>
      </header>

      <div className="flex-1 overflow-y-auto px-6 py-6">
        {messages.length === 0 ? (
          <div className="max-w-lg mx-auto text-center mt-16 animate-fade-in">
            <div className="w-16 h-16 mx-auto mb-6 rounded-2xl bg-accent-muted/40 flex items-center justify-center shadow-glow">
              <Sparkles className="w-8 h-8 text-accent-glow" />
            </div>
            <h2 className="font-display text-2xl font-semibold text-white mb-2">
              Ask anything about your PDFs
            </h2>
            <p className="text-slate-400 text-sm mb-8">
              {!hasReadyDocs
                ? "Upload and index at least one PDF to begin."
                : "Answers are grounded in your uploaded documents with cited sources."}
            </p>
            {hasReadyDocs && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-left">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    className="p-3 rounded-xl border border-border-subtle bg-surface-elevated/50 text-sm text-slate-300 hover:border-accent/40 hover:bg-surface-hover transition-colors text-left"
                    onClick={() => setInput(s)}
                  >
                    {s}
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-6">
            {messages.map((msg) => (
              <ChatMessageBubble
                key={msg.id}
                message={msg}
                onShowSources={
                  msg.role === "assistant" && msg.sources?.length
                    ? onShowSources
                    : undefined
                }
              />
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      <div className="shrink-0 p-4 border-t border-border-subtle bg-surface/80 backdrop-blur">
        <div className="max-w-3xl mx-auto flex gap-2 items-end">
          <textarea
            ref={textareaRef}
            rows={1}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              e.target.style.height = "auto";
              e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`;
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
            placeholder={
              hasReadyDocs
                ? "Ask a question about your documents…"
                : "Upload a PDF first…"
            }
            disabled={!hasReadyDocs || loading}
            className="flex-1 resize-none rounded-xl bg-surface-elevated border border-border px-4 py-3 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-accent/40 disabled:opacity-50"
          />
          {loading ? (
            <button type="button" className="btn-primary shrink-0" onClick={onStop}>
              <Square className="w-4 h-4" />
              Stop
            </button>
          ) : (
            <button
              type="button"
              className="btn-primary shrink-0"
              onClick={submit}
              disabled={!input.trim() || !hasReadyDocs}
            >
              <Send className="w-4 h-4" />
              Send
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
