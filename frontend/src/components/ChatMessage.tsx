/**
 * Single chat bubble: user plain text, assistant markdown (GFM) with optional sources link.
 */
import { Bot, Gauge, User } from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import type { ChatMessage as ChatMessageType } from "../types";

interface Props {
  message: ChatMessageType;
  onShowSources?: () => void;
}

function normalizeMathDelimiters(content: string): string {
  return content
    .replace(/\\\[/g, "$$")
    .replace(/\\\]/g, "$$")
    .replace(/\\\(/g, "$")
    .replace(/\\\)/g, "$");
}

export function ChatMessageBubble({ message, onShowSources }: Props) {
  const isUser = message.role === "user";
  const renderedContent = normalizeMathDelimiters(message.content);
  const usage = message.usage;

  return (
    <div
      className={`flex gap-3 animate-fade-in ${isUser ? "flex-row-reverse" : ""}`}
    >
      <div
        className={`shrink-0 w-9 h-9 rounded-xl flex items-center justify-center ${
          isUser ? "bg-accent-muted text-accent-glow" : "bg-surface-hover text-slate-300"
        }`}
      >
        {isUser ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
      </div>
      <div className={`flex-1 max-w-[85%] ${isUser ? "text-right" : ""}`}>
        <div
          className={`inline-block text-left rounded-2xl px-4 py-3 ${
            isUser
              ? "bg-accent text-white rounded-tr-md"
              : "glass-panel rounded-tl-md"
          }`}
        >
          {isUser ? (
            <p className="text-sm whitespace-pre-wrap">{message.content}</p>
          ) : (
            <div className="prose-chat text-sm">
              {message.streaming && !message.content ? (
                <span className="inline-flex gap-1 text-slate-400">
                  <span className="w-2 h-2 rounded-full bg-accent animate-pulse-soft" />
                  <span className="w-2 h-2 rounded-full bg-accent animate-pulse-soft [animation-delay:0.2s]" />
                  <span className="w-2 h-2 rounded-full bg-accent animate-pulse-soft [animation-delay:0.4s]" />
                </span>
              ) : (
                <ReactMarkdown
                  remarkPlugins={[remarkMath, remarkGfm]}
                  rehypePlugins={[rehypeKatex]}
                >
                  {renderedContent}
                </ReactMarkdown>
              )}
            </div>
          )}
        </div>
        {!isUser && message.sources && message.sources.length > 0 && onShowSources && (
          <button
            type="button"
            className="mt-2 text-xs text-accent-glow hover:underline"
            onClick={onShowSources}
          >
            View {message.sources.length} source
            {message.sources.length !== 1 ? "s" : ""}
          </button>
        )}
        {!isUser && usage && (
          <div className="mt-2 inline-flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-border-subtle bg-surface-elevated/50 px-2.5 py-1.5 text-[11px] text-slate-400">
            <span className="inline-flex items-center gap-1 text-slate-300">
              <Gauge className="w-3 h-3 text-accent-glow" />
              Tokens
            </span>
            <span>Input {usage.input_tokens.toLocaleString()}</span>
            <span>Output {usage.output_tokens.toLocaleString()}</span>
            <span>Total {usage.total_tokens.toLocaleString()}</span>
          </div>
        )}
      </div>
    </div>
  );
}
