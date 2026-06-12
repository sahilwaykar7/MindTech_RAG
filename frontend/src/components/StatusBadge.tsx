/**
 * Visual status pill for document ingest lifecycle (pending → ready / failed).
 */
import { CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";
import type { DocumentStatus } from "../types";

const config: Record<
  DocumentStatus,
  { label: string; className: string; icon: typeof CheckCircle2 }
> = {
  ready: {
    label: "Ready",
    className: "text-emerald-400 bg-emerald-400/10",
    icon: CheckCircle2,
  },
  processing: {
    label: "Processing",
    className: "text-amber-400 bg-amber-400/10",
    icon: Loader2,
  },
  pending: {
    label: "Pending",
    className: "text-slate-400 bg-slate-400/10",
    icon: Clock,
  },
  failed: {
    label: "Failed",
    className: "text-red-400 bg-red-400/10",
    icon: XCircle,
  },
};

/** Renders icon + label from centralized status → style mapping. */
export function StatusBadge({ status }: { status: DocumentStatus }) {
  const { label, className, icon: Icon } = config[status];
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium ${className}`}
    >
      <Icon
        className={`w-3 h-3 ${status === "processing" ? "animate-spin" : ""}`}
      />
      {label}
    </span>
  );
}
