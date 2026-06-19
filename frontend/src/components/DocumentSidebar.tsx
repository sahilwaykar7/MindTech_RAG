/**
 * Left column: PDF upload (drag/drop), document list, and retrieval filters.
 *
 * Checkbox selection limits chat retrieval to specific PDFs when the user
 * wants scoped Q&A instead of searching the entire knowledge base.
 */
import {
  FileText,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { useCallback, useRef, useState } from "react";
import type { DocumentInfo } from "../types";
import { StatusBadge } from "./StatusBadge";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

interface Props {
  documents: DocumentInfo[];
  selectedIds: Set<string>;
  onToggleSelect: (id: string) => void;
  onSelectAll: () => void;
  onClearSelection: () => void;
  onUpload: (file: File) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  onDeleteSelected: () => Promise<void>;
  onReindex: (id: string) => Promise<void>;
  uploading: boolean;
  deletingSelected: boolean;
}

export function DocumentSidebar({
  documents,
  selectedIds,
  onToggleSelect,
  onSelectAll,
  onClearSelection,
  onUpload,
  onDelete,
  onDeleteSelected,
  onReindex,
  uploading,
  deletingSelected,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);

  const handleFiles = useCallback(
    async (files: FileList | null) => {
      if (!files?.length) return;
      for (const file of Array.from(files)) {
        if (file.type === "application/pdf" || file.name.endsWith(".pdf")) {
          await onUpload(file);
        }
      }
    },
    [onUpload]
  );

  const readyCount = documents.filter((d) => d.status === "ready").length;

  return (
    <aside className="flex flex-col h-full w-80 shrink-0 border-r border-border-subtle bg-surface-elevated/50">
      <div className="p-4 border-b border-border-subtle">
        <h2 className="font-display font-semibold text-lg text-white flex items-center gap-2">
          <FileText className="w-5 h-5 text-accent" />
          Knowledge Base
        </h2>
        <p className="text-xs text-slate-500 mt-1">
          {readyCount} indexed · {documents.length} total
        </p>
      </div>

      <div
        className={`mx-4 mt-4 p-6 border-2 border-dashed rounded-xl text-center transition-colors cursor-pointer ${
          dragOver
            ? "border-accent bg-accent-muted/30"
            : "border-border hover:border-accent/50 hover:bg-surface-hover/50"
        }`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          void handleFiles(e.dataTransfer.files);
        }}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,application/pdf"
          multiple
          className="hidden"
          onChange={(e) => void handleFiles(e.target.files)}
        />
        <Upload
          className={`w-8 h-8 mx-auto mb-2 ${uploading ? "animate-pulse text-accent" : "text-slate-500"}`}
        />
        <p className="text-sm font-medium text-slate-300">
          {uploading ? "Uploading & indexing…" : "Drop PDFs or click to upload"}
        </p>
        <p className="text-xs text-slate-500 mt-1">Text-based PDFs only</p>
      </div>

      {documents.length > 0 && (
        <div className="flex flex-wrap gap-2 px-4 mt-3 text-xs">
          <button type="button" className="btn-ghost py-1 px-2" onClick={onSelectAll}>
            Select all ready
          </button>
          {selectedIds.size > 0 && (
            <>
              <button
                type="button"
                className="btn-ghost py-1 px-2"
                onClick={onClearSelection}
                disabled={deletingSelected}
              >
                Clear ({selectedIds.size})
              </button>
              <button
                type="button"
                className="btn-ghost py-1 px-2 text-red-400 hover:text-red-300"
                onClick={() => void onDeleteSelected()}
                disabled={deletingSelected}
                title="Delete selected"
              >
                <Trash2 className="w-3.5 h-3.5" />
                {deletingSelected ? "Deleting..." : `Delete (${selectedIds.size})`}
              </button>
            </>
          )}
        </div>
      )}

      <ul className="flex-1 overflow-y-auto p-3 space-y-2 mt-2">
        {documents.length === 0 ? (
          <li className="text-center text-slate-500 text-sm py-8 px-4">
            No documents yet. Upload a PDF to start chatting.
          </li>
        ) : (
          documents.map((doc) => {
            const selected = selectedIds.has(doc.id);
            const canSelect = doc.status === "ready";
            return (
              <li
                key={doc.id}
                className={`group rounded-xl p-3 border transition-all animate-fade-in ${
                  selected
                    ? "border-accent/60 bg-accent-muted/20 shadow-glow"
                    : "border-border-subtle bg-surface hover:bg-surface-hover"
                }`}
              >
                <div className="flex items-start gap-2">
                  {canSelect && (
                    <input
                      type="checkbox"
                      checked={selected}
                      onChange={() => onToggleSelect(doc.id)}
                      className="mt-1 rounded border-border accent-accent"
                    />
                  )}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-slate-200 truncate" title={doc.filename}>
                      {doc.filename}
                    </p>
                    <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                      <StatusBadge status={doc.status} />
                      <span className="text-xs text-slate-500">
                        {formatBytes(doc.file_size_bytes)}
                        {doc.chunk_count > 0 && ` · ${doc.chunk_count} chunks`}
                      </span>
                    </div>
                    {doc.error_message && (
                      <p className="text-xs text-red-400 mt-1 line-clamp-2">{doc.error_message}</p>
                    )}
                  </div>
                </div>
                <div className="flex gap-1 mt-2 opacity-0 group-hover:opacity-100 transition-opacity">
                  {(doc.status === "ready" || doc.status === "failed") && (
                    <button
                      type="button"
                      className="btn-ghost py-1 text-xs"
                      title="Re-index"
                      onClick={() => void onReindex(doc.id)}
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn-ghost py-1 text-xs text-red-400 hover:text-red-300"
                    title="Delete"
                    onClick={() => void onDelete(doc.id)}
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </li>
            );
          })
        )}
      </ul>
    </aside>
  );
}
