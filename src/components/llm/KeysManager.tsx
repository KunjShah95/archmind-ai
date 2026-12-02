import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, KeyRound, Loader2, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { LlmKey, LlmKeyStatus } from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { EmptyState } from "@/components/PageHeader";
import { cn } from "@/lib/utils";
import { AddKeyDialog } from "./AddKeyDialog";
import { formatRelative, maskHint } from "./format";

const STATUS_STYLE: Record<LlmKeyStatus, string> = {
  active: "border-success/40 bg-success/10 text-success",
  invalid: "border-warning/40 bg-warning/10 text-warning",
  revoked: "border-destructive/40 bg-destructive/10 text-destructive",
};

function initials(name: string) {
  return name.replace(/[^A-Za-z0-9 ]/g, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "AI";
}

export function KeysManager() {
  const qc = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [toDelete, setToDelete] = useState<LlmKey | null>(null);
  const [testing, setTesting] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, { ok: boolean; ms: number }>>({});

  const providers = useQuery({ queryKey: ["llm", "providers"], queryFn: api.llmProviders, staleTime: 5 * 60_000 });
  const keys = useQuery({ queryKey: ["llm", "keys"], queryFn: api.llmKeys });

  const labelFor = (p: string) => providers.data?.find((x) => x.provider === p)?.label ?? p;

  const test = async (k: LlmKey) => {
    setTesting(k.id);
    try {
      const r = await api.llmTestKey(k.id);
      setResults((s) => ({ ...s, [k.id]: { ok: r.ok, ms: r.latency_ms } }));
      if (r.ok) toast.success(`${labelFor(k.provider)} key works (${Math.round(r.latency_ms)} ms)`);
      else toast.error(r.error || "The provider rejected this key");
      qc.invalidateQueries({ queryKey: ["llm", "keys"] });
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Test failed");
    } finally {
      setTesting(null);
    }
  };

  const del = useMutation({
    mutationFn: (id: string) => api.llmDeleteKey(id),
    onSuccess: () => {
      toast.success("Key deleted");
      setToDelete(null);
      qc.invalidateQueries({ queryKey: ["llm", "keys"] });
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "Could not delete key"),
  });

  return (
    <div className="rounded-2xl border border-border bg-card p-5 sm:p-6">
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="section-label mb-1">Bring your own key</div>
          <h3 className="font-display font-semibold">Provider keys</h3>
          <p className="text-xs text-muted-foreground">Route analyses through your own accounts. Keys are encrypted at rest and never shown again.</p>
        </div>
        <button
          type="button"
          onClick={() => setAdding(true)}
          disabled={!providers.data?.length}
          className="btn-glow inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold text-white transition-all hover:-translate-y-px disabled:opacity-50"
        >
          <Plus className="h-4 w-4" /> Add key
        </button>
      </div>

      {keys.isLoading ? (
        <div className="space-y-2" aria-busy="true">
          {[0, 1].map((i) => <div key={i} className="h-16 animate-pulse rounded-xl bg-muted/50" />)}
        </div>
      ) : keys.isError ? (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm">
          {keys.error instanceof Error ? keys.error.message : "Could not load keys"}{" "}
          <button className="underline" onClick={() => keys.refetch()}>Retry</button>
        </div>
      ) : !keys.data?.length ? (
        <EmptyState
          icon={KeyRound}
          className="rounded-xl border border-dashed border-border"
          action={<Button size="sm" variant="outline" onClick={() => setAdding(true)} disabled={!providers.data?.length}>Add your first key</Button>}
        >
          No keys yet. ArchMind uses its platform keys until you add your own.
        </EmptyState>
      ) : (
        <ul className="space-y-2.5" aria-label="Provider keys">
          {keys.data.map((k) => {
            const r = results[k.id];
            return (
              <li key={k.id} className="hover-lift flex flex-wrap items-center gap-3 rounded-xl border border-border bg-background/40 p-3.5">
                <div
                  aria-hidden
                  className="grid h-10 w-10 shrink-0 place-items-center rounded-lg border border-primary/30 bg-primary/10 font-mono text-xs font-bold text-primary"
                >
                  {initials(labelFor(k.provider))}
                </div>
                <div className="min-w-0 flex-1 basis-48">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate text-sm font-medium">{k.label || labelFor(k.provider)}</span>
                    <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide", STATUS_STYLE[k.status])}>
                      {k.status}
                    </span>
                  </div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
                    <span>{labelFor(k.provider)}</span>
                    <span className="font-mono" aria-label="Key ending">{maskHint(k.key_hint)}</span>
                    <span>{k.last_used_at ? `Last used ${formatRelative(k.last_used_at)}` : "Never used"}</span>
                    {r && (
                      <span className={r.ok ? "text-success" : "text-destructive"}>
                        {r.ok ? `OK · ${Math.round(r.ms)} ms` : "Test failed"}
                      </span>
                    )}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  <Button size="sm" variant="outline" onClick={() => test(k)} disabled={testing === k.id} aria-label={`Test ${k.label || labelFor(k.provider)} key`}>
                    {testing === k.id ? <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" /> : <Activity className="mr-1.5 h-3.5 w-3.5" />}
                    Test
                  </Button>
                  <Button size="icon" variant="ghost" className="h-8 w-8 text-muted-foreground hover:text-destructive" onClick={() => setToDelete(k)} aria-label={`Delete ${k.label || labelFor(k.provider)} key`}>
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <AddKeyDialog open={adding} onOpenChange={setAdding} providers={providers.data ?? []} />

      <AlertDialog open={!!toDelete} onOpenChange={(o) => !o && setToDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this key?</AlertDialogTitle>
            <AlertDialogDescription>
              {toDelete ? `${toDelete.label || labelFor(toDelete.provider)} (${maskHint(toDelete.key_hint)}) ` : ""}
              will be permanently removed. Requests will fall back to other keys or platform keys unless "Use only my keys" is on.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={(e) => { e.preventDefault(); if (toDelete) del.mutate(toDelete.id); }}
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            >
              {del.isPending ? "Deleting…" : "Delete key"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
