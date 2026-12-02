import type { LlmTier } from "@/lib/types";

/** Format USD; tiny non-zero amounts keep enough precision to be meaningful. */
export function formatUsd(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return "—";
  if (v === 0) return "$0.00";
  const sign = v < 0 ? "-" : "";
  const abs = Math.abs(v);
  if (abs < 0.01) return `${sign}$${abs.toFixed(4)}`;
  if (abs < 100) return `${sign}$${abs.toFixed(2)}`;
  return `${sign}$${Math.round(abs).toLocaleString("en-US")}`;
}

/** Mask a key hint as ••••abcd. Only ever receives the server-provided hint. */
export function maskHint(hint: string | null | undefined): string {
  const tail = (hint ?? "").replace(/[^A-Za-z0-9_-]/g, "").slice(-4);
  return tail ? `••••${tail}` : "••••";
}

export function formatCount(n: number): string {
  if (n >= 10_000_000) return `${Math.round(n / 1_000_000)}M`;
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 10_000) return `${Math.round(n / 1000)}k`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}

/** Budget usage as a percentage (may exceed 100); null when there is no usable budget. */
export function budgetPercent(spent: number, budget: number | null | undefined): number | null {
  if (budget == null || !(budget > 0)) return null;
  return Math.max(0, Math.round((spent / budget) * 100));
}

export type BudgetLevel = "ok" | "warn" | "over";
export function budgetLevel(pct: number): BudgetLevel {
  return pct >= 100 ? "over" : pct >= 80 ? "warn" : "ok";
}

export const TIER_STYLES: Record<LlmTier, { label: string; badge: string; dot: string; chart: string }> = {
  light: {
    label: "Light",
    badge: "border-sky-500/40 bg-sky-500/10 text-sky-600 dark:text-sky-300",
    dot: "bg-sky-500",
    chart: "hsl(199 89% 48%)",
  },
  standard: {
    label: "Standard",
    badge: "border-violet-500/40 bg-violet-500/10 text-violet-600 dark:text-violet-300",
    dot: "bg-violet-500",
    chart: "hsl(262 83% 62%)",
  },
  heavy: {
    label: "Heavy",
    badge: "border-primary/40 bg-primary/10 text-primary",
    dot: "bg-primary",
    chart: "hsl(14 100% 58%)",
  },
};

export function tierStyle(tier: string) {
  return TIER_STYLES[tier as LlmTier] ?? TIER_STYLES.standard;
}

export function formatRelative(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "Never";
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "Never";
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)}d ago`;
  return new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export const TASK_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "chat", label: "Chat" },
  { value: "agent_analysis", label: "Per-agent analysis" },
  { value: "mediator", label: "Mediator" },
  { value: "redesign", label: "Redesign" },
  { value: "vision_extraction", label: "Vision (diagram image)" },
  { value: "a2a_turn", label: "Agent debate" },
  { value: "doc_snippets", label: "Docs generation" },
];

export function taskLabel(task: string): string {
  return TASK_OPTIONS.find((t) => t.value === task)?.label ?? task.replace(/_/g, " ");
}
