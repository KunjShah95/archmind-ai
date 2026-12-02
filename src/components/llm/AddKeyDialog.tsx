import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Loader2, Lock, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import type { LlmProvider, LlmTier } from "@/lib/types";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

const TIERS: LlmTier[] = ["light", "standard", "heavy"];

export function AddKeyDialog({
  open,
  onOpenChange,
  providers,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  providers: LlmProvider[];
}) {
  const qc = useQueryClient();
  const [provider, setProvider] = useState("");
  const [label, setLabel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [models, setModels] = useState<Record<LlmTier, string>>({ light: "", standard: "", heavy: "" });
  const [advanced, setAdvanced] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ message: string; status: number } | null>(null);
  const keyRef = useRef<HTMLInputElement>(null);

  const selected = providers.find((p) => p.provider === provider);

  // A URL entered for one provider must never follow the user to another one.
  const changeProvider = (next: string) => {
    setProvider(next);
    setBaseUrl("");
  };

  useEffect(() => {
    if (open) {
      setProvider((cur) => cur || providers[0]?.provider || "");
    } else {
      // Always wipe secrets when the dialog closes.
      setApiKey("");
      setLabel("");
      setBaseUrl("");
      setModels({ light: "", standard: "", heavy: "" });
      setAdvanced(false);
      setError(null);
      setBusy(false);
    }
  }, [open, providers]);

  const canSubmit = Boolean(provider) && apiKey.trim().length > 0 && (!selected?.requires_base_url || baseUrl.trim().length > 0) && !busy;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    // Take the secret out of component state immediately, whatever happens next.
    const secret = apiKey.trim();
    setApiKey("");
    if (keyRef.current) keyRef.current.value = "";
    setBusy(true);
    setError(null);
    const overrides: Partial<Record<LlmTier, string>> = {};
    for (const t of TIERS) if (models[t].trim()) overrides[t] = models[t].trim();
    try {
      // Plain call (not useMutation): mutation variables would be retained in the query client.
      await api.llmAddKey({
        provider,
        api_key: secret,
        ...(label.trim() ? { label: label.trim() } : {}),
        ...(baseUrl.trim() ? { base_url: baseUrl.trim() } : {}),
        ...(Object.keys(overrides).length ? { models: overrides } : {}),
      });
      await qc.invalidateQueries({ queryKey: ["llm", "keys"] });
      toast.success("Key added. It is encrypted and will not be shown again.");
      onOpenChange(false);
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      setError({ message: err instanceof Error ? err.message : "Could not add key", status });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="font-display">Add provider key</DialogTitle>
          <DialogDescription>Bring your own key. Calls routed to it are billed by the provider, not by ArchMind.</DialogDescription>
        </DialogHeader>

        <form onSubmit={submit} className="space-y-4" autoComplete="off" data-testid="add-key-form">
          <div className="space-y-1.5">
            <Label htmlFor="llm-provider">Provider</Label>
            <Select value={provider} onValueChange={changeProvider}>
              <SelectTrigger id="llm-provider" aria-label="Provider">
                <SelectValue placeholder="Select a provider" />
              </SelectTrigger>
              <SelectContent>
                {providers.map((p) => (
                  <SelectItem key={p.provider} value={p.provider}>
                    {p.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {selected && (
              <p className="text-xs text-muted-foreground">
                Default models: {TIERS.map((t) => selected.default_models[t]).filter(Boolean).join(" / ")}
                {selected.supports_vision ? " · supports vision" : ""}
              </p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="llm-api-key">API key</Label>
            <Input
              id="llm-api-key"
              ref={keyRef}
              type="password"
              name="llm-secret"
              autoComplete="off"
              autoCorrect="off"
              autoCapitalize="off"
              spellCheck={false}
              data-lpignore="true"
              data-1p-ignore="true"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              onCopy={(e) => e.preventDefault()}
              onCut={(e) => e.preventDefault()}
              placeholder="Paste your key"
              className="font-mono"
            />
            <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
              <Lock className="mt-0.5 h-3 w-3 shrink-0 text-primary" />
              Encrypted at rest. Shown once, never retrievable. Copying from this field is disabled.
            </p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="llm-label">Label <span className="text-muted-foreground font-normal">(optional)</span></Label>
            <Input id="llm-label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Team production key" maxLength={60} autoComplete="off" />
          </div>

          {selected?.requires_base_url && (
            <div className="space-y-1.5">
              <Label htmlFor="llm-base-url">Base URL</Label>
              <Input
                id="llm-base-url"
                type="url"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="https://your-endpoint.example.com/v1"
                autoComplete="off"
              />
            </div>
          )}

          <Collapsible open={advanced} onOpenChange={setAdvanced}>
            <CollapsibleTrigger asChild>
              <button type="button" className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground">
                <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", advanced && "rotate-180")} />
                Advanced: model overrides
              </button>
            </CollapsibleTrigger>
            <CollapsibleContent className="mt-3 grid gap-3 sm:grid-cols-3">
              {TIERS.map((t) => (
                <div key={t} className="space-y-1.5">
                  <Label htmlFor={`llm-model-${t}`} className="capitalize">{t}</Label>
                  <Input
                    id={`llm-model-${t}`}
                    value={models[t]}
                    onChange={(e) => setModels((m) => ({ ...m, [t]: e.target.value }))}
                    placeholder={selected?.default_models[t] ?? "default"}
                    className="font-mono text-xs"
                    autoComplete="off"
                  />
                </div>
              ))}
              <p className="text-xs text-muted-foreground sm:col-span-3">Leave blank to use the provider defaults for each tier.</p>
            </CollapsibleContent>
          </Collapsible>

          {error && (
            <div role="alert" className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-xs">
              <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-destructive" />
              <div>
                {error.status === 503 && <div className="mb-0.5 font-semibold">Encryption is not configured on this server</div>}
                {error.status === 409 && <div className="mb-0.5 font-semibold">Key limit reached</div>}
                <div className="text-muted-foreground">{error.message}</div>
              </div>
            </div>
          )}

          <DialogFooter className="gap-2 sm:gap-0">
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
            <button
              type="submit"
              disabled={!canSubmit}
              className="btn-glow inline-flex items-center justify-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold text-white transition-all disabled:opacity-50"
            >
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {busy ? "Verifying key…" : "Add key"}
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
