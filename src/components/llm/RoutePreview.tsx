import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Loader2, Route } from "lucide-react";
import { api } from "@/lib/api";
import type { LlmRoutePreview } from "@/lib/types";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { TASK_OPTIONS, formatUsd, tierStyle } from "./format";

export function RoutePreview() {
  const [task, setTask] = useState("agent_analysis");
  const [nodes, setNodes] = useState("12");
  const [edges, setEdges] = useState("15");
  const [result, setResult] = useState<LlmRoutePreview | null>(null);

  const preview = useMutation({
    mutationFn: () =>
      api.llmRoutePreview({
        task,
        node_count: Math.max(0, parseInt(nodes, 10) || 0),
        edge_count: Math.max(0, parseInt(edges, 10) || 0),
      }),
    onSuccess: setResult,
  });

  const ts = result ? tierStyle(result.tier) : null;

  return (
    <div className="rounded-2xl border border-border bg-card p-5 sm:p-6">
      <div className="section-label mb-1">Simulator</div>
      <h3 className="font-display font-semibold">How would this be routed?</h3>
      <p className="mb-5 text-xs text-muted-foreground">Try a task and diagram size to see which tier and model your preferences would pick.</p>

      <form
        className="grid gap-3 sm:grid-cols-[1.4fr_1fr_1fr_auto] sm:items-end"
        onSubmit={(e) => { e.preventDefault(); preview.mutate(); }}
      >
        <div className="space-y-1.5">
          <Label htmlFor="rp-task">Task</Label>
          <Select value={task} onValueChange={setTask}>
            <SelectTrigger id="rp-task" aria-label="Task"><SelectValue /></SelectTrigger>
            <SelectContent>
              {TASK_OPTIONS.map((t) => <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="rp-nodes">Nodes</Label>
          <Input id="rp-nodes" type="number" min={0} max={5000} value={nodes} onChange={(e) => setNodes(e.target.value)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="rp-edges">Edges</Label>
          <Input id="rp-edges" type="number" min={0} max={20000} value={edges} onChange={(e) => setEdges(e.target.value)} />
        </div>
        <button
          type="submit"
          disabled={preview.isPending}
          className="btn-glow inline-flex h-10 items-center justify-center gap-1.5 rounded-xl px-4 text-sm font-semibold text-white transition-all hover:-translate-y-px disabled:opacity-60"
        >
          {preview.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Route className="h-4 w-4" />}
          Preview
        </button>
      </form>

      {preview.isError && (
        <div role="alert" className="mt-4 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-xs">
          {preview.error instanceof Error ? preview.error.message : "Preview failed"}
        </div>
      )}

      {result && ts && (
        <div className="mt-5 rounded-xl border border-border bg-background/40 p-4" data-testid="route-result" aria-live="polite">
          <div className="flex flex-wrap items-center gap-2">
            <span className={cn("rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide", ts.badge)}>{ts.label} tier</span>
            <span className={cn("rounded-full border px-2.5 py-0.5 text-xs font-medium", result.byok ? "border-success/40 bg-success/10 text-success" : "border-border text-muted-foreground")}>
              {result.byok ? "Your key (BYOK)" : "Platform key"}
            </span>
          </div>
          <dl className="mt-3 grid gap-3 sm:grid-cols-3">
            <div>
              <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">Model</dt>
              <dd className="mt-0.5 break-all font-mono text-sm">{result.model ?? "—"}</dd>
              {result.provider && <dd className="text-xs text-muted-foreground">{result.provider}</dd>}
            </div>
            <div>
              <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">Est. cost</dt>
              <dd className="mt-0.5 font-display text-lg font-semibold">{formatUsd(result.est_cost_usd)}</dd>
            </div>
          </dl>
          {result.reasons.length > 0 && (
            <ul className="mt-3 space-y-1 border-t border-border pt-3 text-xs text-muted-foreground">
              {result.reasons.map((r, i) => (
                <li key={i} className="flex gap-2"><span aria-hidden className={cn("mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full", ts.dot)} />{r}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
