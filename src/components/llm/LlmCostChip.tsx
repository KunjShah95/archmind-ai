import { useQuery } from "@tanstack/react-query";
import { Coins } from "lucide-react";
import { api } from "@/lib/api";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { formatUsd, taskLabel, tierStyle } from "./format";

/**
 * Compact "LLM cost" chip for an analysis. Fails silently: renders nothing on
 * error, while loading, or when there were no LLM calls.
 */
export function LlmCostChip({ analysisId, className }: { analysisId?: string; className?: string }) {
  const { data } = useQuery({
    queryKey: ["llm", "analysis-cost", analysisId],
    queryFn: () => api.analysisLlmCost(analysisId!),
    enabled: Boolean(analysisId),
    retry: false,
    staleTime: 60_000,
  });
  if (!data || !data.calls) return null;

  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className={`inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1 text-xs font-medium text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground ${className ?? ""}`}
          aria-label={`LLM cost ${formatUsd(data.total_cost_usd)}`}
        >
          <Coins className="h-3 w-3 text-primary" />
          LLM cost <span className="tabular-nums text-foreground">{formatUsd(data.total_cost_usd)}</span>
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-72 text-xs">
        <div className="mb-2 flex items-baseline justify-between">
          <span className="font-display text-sm font-semibold">LLM cost</span>
          <span className="text-muted-foreground">{data.calls} calls</span>
        </div>
        {data.by_tier.length > 0 && (
          <ul className="mb-3 space-y-1">
            {data.by_tier.map((t) => (
              <li key={t.tier} className="flex items-center justify-between">
                <span className="flex items-center gap-1.5"><span aria-hidden className={`h-2 w-2 rounded-full ${tierStyle(t.tier).dot}`} />{tierStyle(t.tier).label} · {t.calls}</span>
                <span className="tabular-nums">{formatUsd(t.cost_usd)}</span>
              </li>
            ))}
          </ul>
        )}
        {data.by_task.length > 0 && (
          <ul className="space-y-1 border-t border-border pt-2">
            {data.by_task.map((t) => (
              <li key={t.task} className="flex items-center justify-between text-muted-foreground">
                <span>{taskLabel(t.task)} · {t.calls}</span>
                <span className="tabular-nums text-foreground">{formatUsd(t.cost_usd)}</span>
              </li>
            ))}
          </ul>
        )}
      </PopoverContent>
    </Popover>
  );
}
