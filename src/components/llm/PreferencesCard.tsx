import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { LlmCostMode, LlmPreferences } from "@/lib/types";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";

const MODES: Array<{ value: LlmCostMode; label: string; hint: string }> = [
  { value: "auto", label: "Auto (recommended)", hint: "Light models for simple tasks, heavy ones only where reasoning depth pays off." },
  { value: "cheapest", label: "Cheapest", hint: "Always pick the lowest-cost tier that can finish the job. Quality may dip on large diagrams." },
  { value: "quality", label: "Best quality", hint: "Use the strongest model everywhere. Highest cost." },
];

export function PreferencesCard() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["llm", "preferences"], queryFn: api.llmPreferences });
  const [budget, setBudget] = useState("");

  useEffect(() => {
    if (data) setBudget(data.monthly_budget_usd == null ? "" : String(data.monthly_budget_usd));
  }, [data]);

  const save = useMutation({
    mutationFn: (p: LlmPreferences) => api.llmSavePreferences(p),
    onMutate: async (next) => {
      await qc.cancelQueries({ queryKey: ["llm", "preferences"] });
      const prev = qc.getQueryData<LlmPreferences>(["llm", "preferences"]);
      qc.setQueryData(["llm", "preferences"], next);
      return { prev };
    },
    onError: (e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(["llm", "preferences"], ctx.prev);
      toast.error(e instanceof Error ? e.message : "Could not save preferences");
    },
    onSuccess: () => toast.success("Routing preferences saved"),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["llm", "preferences"] });
      qc.invalidateQueries({ queryKey: ["llm", "usage"] });
    },
  });

  const prefs: LlmPreferences = data ?? { cost_mode: "auto", monthly_budget_usd: null, byok_only: false };
  const update = (patch: Partial<LlmPreferences>) => save.mutate({ ...prefs, ...patch });

  const commitBudget = () => {
    const raw = budget.trim();
    const n = raw === "" ? null : Number(raw);
    if (n !== null && (!Number.isFinite(n) || n < 0)) {
      toast.error("Enter a valid budget in USD");
      setBudget(prefs.monthly_budget_usd == null ? "" : String(prefs.monthly_budget_usd));
      return;
    }
    const next = n === 0 ? null : n;
    if (next !== prefs.monthly_budget_usd) update({ monthly_budget_usd: next });
  };

  const activeMode = MODES.find((m) => m.value === prefs.cost_mode) ?? MODES[0];

  return (
    <div className="rounded-2xl border border-border bg-card p-5 sm:p-6" aria-busy={isLoading}>
      <div className="section-label mb-1">Routing</div>
      <h3 className="font-display font-semibold">Routing preferences</h3>
      <p className="mb-5 text-xs text-muted-foreground">Decide how ArchMind trades cost against quality when choosing a model.</p>

      <div className="space-y-5">
        <div>
          <Label id="cost-mode-label">Cost mode</Label>
          <div role="radiogroup" aria-labelledby="cost-mode-label" className="mt-1.5 grid gap-1 rounded-xl border border-border bg-background/50 p-1 sm:grid-cols-3">
            {MODES.map((m) => (
              <button
                key={m.value}
                type="button"
                role="radio"
                aria-checked={prefs.cost_mode === m.value}
                disabled={isLoading}
                onClick={() => prefs.cost_mode !== m.value && update({ cost_mode: m.value })}
                className={cn(
                  "rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  prefs.cost_mode === m.value ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
                )}
              >
                {m.label}
              </button>
            ))}
          </div>
          <p className="mt-2 text-xs text-muted-foreground" aria-live="polite">{activeMode.hint}</p>
        </div>

        <div className="grid gap-1.5 sm:max-w-xs">
          <Label htmlFor="llm-budget">Monthly budget (USD, optional)</Label>
          <div className="relative">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">$</span>
            <Input
              id="llm-budget"
              inputMode="decimal"
              className="pl-7"
              placeholder="No limit"
              value={budget}
              disabled={isLoading}
              onChange={(e) => setBudget(e.target.value.replace(/[^0-9.]/g, ""))}
              onBlur={commitBudget}
              onKeyDown={(e) => e.key === "Enter" && (e.currentTarget.blur())}
            />
          </div>
          <p className="text-xs text-muted-foreground">Applies to platform-billed usage. You are warned as you approach it.</p>
        </div>

        <div className="flex items-start justify-between gap-4 rounded-xl border border-border bg-background/40 p-3.5">
          <div>
            <Label htmlFor="byok-only" className="text-sm">Use only my keys</Label>
            <p className="text-xs text-muted-foreground">Never fall back to platform keys. Requests fail if none of your keys can serve them.</p>
          </div>
          <Switch id="byok-only" checked={prefs.byok_only} disabled={isLoading} onCheckedChange={(v) => update({ byok_only: v })} />
        </div>
      </div>
    </div>
  );
}
