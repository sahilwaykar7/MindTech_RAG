/**
 * Right drawer listing RAG retrieval hits (filename, page, score, excerpt).
 *
 * Data comes from the SSE `meta` event before tokens stream in.
 */
import { BookOpen, X } from "lucide-react";
import type { SourceChunk } from "../types";

interface Props {
  sources: SourceChunk[];
  onClose: () => void;
}

export function SourcePanel({ sources, onClose }: Props) {
  if (sources.length === 0) return null;

  return (
    <div className="w-96 shrink-0 border-l border-border-subtle bg-surface-elevated/30 flex flex-col h-full animate-fade-in">
      <div className="flex items-center justify-between p-4 border-b border-border-subtle">
        <h3 className="font-display font-semibold text-sm text-white flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-accent" />
          Sources ({sources.length})
        </h3>
        <button type="button" className="btn-ghost p-1" onClick={onClose} aria-label="Close sources">
          <X className="w-4 h-4" />
        </button>
      </div>
      <ul className="flex-1 overflow-y-auto p-3 space-y-3">
        {sources.map((src, i) => (
          <li
            key={`${src.document_id}-${i}`}
            className="p-3 rounded-xl bg-surface border border-border-subtle"
          >
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium text-accent-glow">Source {i + 1}</span>
              <span className="text-xs text-slate-500">
                {(src.score * 100).toFixed(0)}% match
              </span>
            </div>
            <p className="text-xs font-medium text-slate-300 truncate">{src.filename}</p>
            {src.page != null && (
              <p className="text-xs text-slate-500 mt-0.5">Page {src.page}</p>
            )}
            <p className="text-xs text-slate-400 mt-2 leading-relaxed line-clamp-4">
              {src.excerpt}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}
