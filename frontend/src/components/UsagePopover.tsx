import { BarChart3 } from "lucide-react";
import type { TokenUsage, UsageSummary } from "../types";

interface Props {
  open: boolean;
  sessionUsage: TokenUsage;
  usageSummary: UsageSummary | null;
  onToggle: () => void;
}

function formatTokens(value: number): string {
  return value.toLocaleString();
}

function emptyUsage(): TokenUsage {
  return {
    input_tokens: 0,
    output_tokens: 0,
    total_tokens: 0,
  };
}

function UsageBlock({ label, usage }: { label: string; usage: TokenUsage }) {
  return (
    <div className="rounded-lg border border-border-subtle bg-surface/60 p-3">
      <div className="mb-2 flex items-center justify-between gap-3">
        <span className="text-xs font-medium text-slate-200">{label}</span>
        <span className="text-xs text-accent-glow">
          {formatTokens(usage.total_tokens)}
        </span>
      </div>
      <div className="grid grid-cols-3 gap-2 text-[11px]">
        <div>
          <div className="text-slate-500">Input</div>
          <div className="text-slate-300">
            {formatTokens(usage.input_tokens)}
          </div>
        </div>
        <div>
          <div className="text-slate-500">Output</div>
          <div className="text-slate-300">
            {formatTokens(usage.output_tokens)}
          </div>
        </div>
        <div>
          <div className="text-slate-500">Total</div>
          <div className="text-slate-300">
            {formatTokens(usage.total_tokens)}
          </div>
        </div>
      </div>
    </div>
  );
}

export function UsagePopover({
  open,
  sessionUsage,
  usageSummary,
  onToggle,
}: Props) {
  const today = usageSummary?.today ?? emptyUsage();
  const monthly = usageSummary?.monthly ?? emptyUsage();
  const lifetime = usageSummary?.lifetime ?? emptyUsage();

  return (
    <div className="relative">
      <button
        type="button"
        className="btn-ghost text-xs"
        onClick={onToggle}
        aria-expanded={open}
      >
        <BarChart3 className="w-4 h-4" />
        Usage
      </button>
      {open && (
        <div className="absolute right-0 top-full z-30 mt-2 w-[min(22rem,calc(100vw-2rem))] rounded-xl border border-border-subtle bg-surface-elevated p-3 shadow-2xl">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <div className="text-sm font-semibold text-white">
                Token usage
              </div>
              <div className="text-xs text-slate-500">
                Input, output, and total tokens
              </div>
            </div>
          </div>
          <div className="space-y-2">
            <UsageBlock label="Today" usage={today} />
            <UsageBlock label="This session" usage={sessionUsage} />
            <UsageBlock label="This month" usage={monthly} />
            <UsageBlock label="Lifetime" usage={lifetime} />
          </div>
        </div>
      )}
    </div>
  );
}
