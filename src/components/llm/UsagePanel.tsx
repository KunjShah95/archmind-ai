import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";
import { Coins } from "lucide-react";
import { api } from "@/lib/api";
import { ChartContainer, ChartTooltip, ChartTooltipContent } from "@/components/ui/chart";
import { EmptyState } from "@/components/PageHeader";
import { cn } from "@/lib/utils";
import { budgetLevel, budgetPercent, formatCount, formatUsd, tierStyle } from "./format";

const RANGES = [7, 30, 90] as const;

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="hover-lift rounded-xl border border-border bg-background/40 p-4">
      <div className="text-[11px] uppercase tracking-wider text-muted-foreground">{label}</div>
      <div className="mt-1 font-display text-2xl font-semibold tabular-nums">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-muted-foreground">{sub}</div>}
    </div>
  );
}

function BreakdownRow({ name, dot, calls, cost, max }: { name: string; dot?: string; calls: number; cost: number; max: number }) {
  const w = max > 0 ? Math.max(2, (cost / max) * 100) : 0;
  return (
    <li>
      <div className="mb-1 flex items-center justify-between gap-2 text-xs">
        <span className="flex items-center gap-1.5 font-medium">
          {dot && <span aria-hidden className={cn("h-2 w-2 rounded-full", dot)} />}
          {name}
        </span>
        <span className="tabular-nums text-muted-foreground">{formatCount(calls)} calls · <span className="text-foreground">{formatUsd(cost)}</span></span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden>
        <div className={cn("h-full rounded-full", dot ?? "bg-primary")} style={{ width: `${w}%` }} />
      </div>
    </li>
  );
}

export function UsagePanel() {
  const [days, setDays] = useState<number>(30);
  const providers = useQuery({ queryKey: ["llm", "providers"], queryFn: api.llmProviders, staleTime: 5 * 60_000 });
  const provLabel = (p: string) => providers.data?.find((x) => x.provider === p)?.label ?? p;
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["llm", "usage", days],
    queryFn: () => api.llmUsage(days),
  });

  const pct = data?.budget ? budgetPercent(data.budget.spent_this_month_usd, data.budget.monthly_budget_usd) : null;
  const level = pct == null ? "ok" : budgetLevel(pct);
  const maxTier = Math.max(0, ...(data?.by_tier.map((t) => t.cost_usd) ?? []));
  const maxProv = Math.max(0, ...(data?.by_provider.map((t) => t.cost_usd) ?? []));
  const byokShare = data && data.total_calls > 0 ? Math.round((data.byok_calls / data.total_calls) * 100) : 0;

  return (
    <div className="rounded-2xl border border-border bg-card p-5 sm:p-6" aria-busy={isLoading}>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="section-label mb-1">Usage</div>
          <h3 className="font-display font-semibold">Usage & cost</h3>
          <p className="text-xs text-muted-foreground">Estimated from token counts and published provider prices.</p>
        </div>
        <div className="inline-flex rounded-lg border border-border bg-background/50 p-0.5" role="group" aria-label="Date range">
          {RANGES.map((r) => (
            <button
              key={r}
              type="button"
              aria-pressed={days === r}
              onClick={() => setDays(r)}
              className={cn("h-7 rounded-md px-3 text-xs font-medium transition-colors", days === r ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground")}
            >
              {r}d
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-hidden>
          {[0, 1, 2, 3].map((i) => <div key={i} className="h-24 animate-pulse rounded-xl bg-muted/50" />)}
        </div>
      ) : isError ? (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm">
          {error instanceof Error ? error.message : "Could not load usage"} <button className="underline" onClick={() => refetch()}>Retry</button>
        </div>
      ) : !data || data.total_calls === 0 ? (
        <EmptyState icon={Coins} className="rounded-xl border border-dashed border-border">
          No LLM usage in the last {days} days. Run an analysis and your spend will show up here.
        </EmptyState>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Spend" value={formatUsd(data.total_cost_usd)} sub={`last ${days} days`} />
            <Stat label="Calls" value={formatCount(data.total_calls)} sub="LLM requests" />
            <Stat label="BYOK vs platform" value={`${byokShare}% / ${100 - byokShare}%`} sub={`${formatCount(data.byok_calls)} yours · ${formatCount(data.platform_calls)} platform`} />
            <Stat label="Saved vs always-heavy" value={formatUsd(data.saved_vs_heavy_usd)} sub="thanks to smart routing" />
          </div>

          {data.budget && pct != null && (
            <div className="rounded-xl border border-border bg-background/40 p-4">
              <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2 text-sm">
                <span className="font-medium">Monthly budget</span>
                <span className="tabular-nums text-muted-foreground">
                  {formatUsd(data.budget.spent_this_month_usd)} of {formatUsd(data.budget.monthly_budget_usd)} · <span className="font-semibold text-foreground">{pct}%</span>
                </span>
              </div>
              <div
                role="progressbar"
                aria-label="Monthly budget used"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.min(pct, 100)}
                className="h-2.5 overflow-hidden rounded-full bg-muted"
              >
                <div
                  className={cn("h-full rounded-full transition-all", level === "over" ? "bg-destructive" : level === "warn" ? "bg-warning" : "bg-primary")}
                  style={{ width: `${Math.min(pct, 100)}%` }}
                />
              </div>
              {level !== "ok" && (
                <p className={cn("mt-2 text-xs", level === "over" ? "text-destructive" : "text-warning")}>
                  {level === "over" ? "Budget exceeded for this month." : "You have used over 80% of this month's budget."}
                </p>
              )}
            </div>
          )}

          <div>
            <h4 className="mb-2 text-sm font-medium">Spend by day</h4>
            <ChartContainer
              config={{ cost_usd: { label: "Spend", color: "hsl(var(--primary))" } }}
              className="aspect-auto h-56 w-full sm:h-64"
            >
              <BarChart data={data.by_day} margin={{ top: 8, right: 8, left: 0, bottom: 18 }} accessibilityLayer>
                <CartesianGrid vertical={false} strokeDasharray="3 3" />
                <XAxis
                  dataKey="date"
                  tickLine={false}
                  axisLine={false}
                  tickMargin={8}
                  minTickGap={24}
                  tickFormatter={(d: string) => new Date(d + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" })}
                  label={{ value: "Date", position: "insideBottom", offset: -14, fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={68}
                  tickFormatter={(v: number) => formatUsd(v)}
                  label={{ value: "USD", angle: -90, position: "insideLeft", offset: 4, fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                />
                <ChartTooltip
                  cursor={{ fill: "hsl(var(--muted) / 0.5)" }}
                  content={
                    <ChartTooltipContent
                      labelFormatter={(_l, p) => {
                        const d = p?.[0]?.payload as { date: string; calls: number } | undefined;
                        return d ? `${new Date(d.date + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })} · ${d.calls} calls` : "";
                      }}
                      formatter={(v) => <span className="font-mono font-medium tabular-nums">{formatUsd(Number(v))}</span>}
                    />
                  }
                />
                <Bar dataKey="cost_usd" fill="var(--color-cost_usd)" radius={[3, 3, 0, 0]} maxBarSize={28} />
              </BarChart>
            </ChartContainer>
          </div>

          <div className="grid gap-6 md:grid-cols-2">
            <div>
              <h4 className="mb-3 text-sm font-medium">By tier</h4>
              <ul className="space-y-3">
                {data.by_tier.map((t) => {
                  const s = tierStyle(t.tier);
                  return <BreakdownRow key={t.tier} name={s.label} dot={s.dot} calls={t.calls} cost={t.cost_usd} max={maxTier} />;
                })}
              </ul>
            </div>
            <div>
              <h4 className="mb-3 text-sm font-medium">By provider</h4>
              <ul className="space-y-3">
                {data.by_provider.map((p) => <BreakdownRow key={p.provider} name={provLabel(p.provider)} calls={p.calls} cost={p.cost_usd} max={maxProv} />)}
              </ul>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
