import { ArrowDownToLine, ArrowUpFromLine, Trash2, X } from "lucide-react";
import type { A2AMessage, Severity } from "@/lib/types";
import { SEVERITY_META } from "@/lib/types";
import { actor } from "@/components/a2a/meta-data";
import { AgentAvatar } from "@/components/a2a/meta";
import { TYPE_META } from "@/components/a2a/logic";
import { cn } from "@/lib/utils";

export type DrawerFinding = {
  id: string;
  agent: string;
  severity: Severity;
  title: string;
  recommendation: string;
};

type Props = {
  label: string;
  nodeId: string;
  findings: DrawerFinding[];
  messages: A2AMessage[];
  upstream: { id: string; label: string }[];
  downstream: { id: string; label: string }[];
  editMode: boolean;
  onClose: () => void;
  onDelete: () => void;
  onJump: (id: string) => void;
  onSelectMessage?: (m: A2AMessage) => void;
};

function Chips({ items, onJump, empty }: { items: { id: string; label: string }[]; onJump: (id: string) => void; empty: string }) {
  if (!items.length) return <p className="text-xs text-muted-foreground">{empty}</p>;
  return (
    <div className="flex flex-wrap gap-1">
      {items.map((n) => (
        <button
          key={n.id}
          type="button"
          onClick={() => onJump(n.id)}
          className="rounded-md border border-border bg-background/60 px-1.5 py-0.5 text-[11px] hover:border-primary/50"
        >
          {n.label}
        </button>
      ))}
    </div>
  );
}

export function NodeDrawer(p: Props) {
  return (
    <aside
      data-testid="node-drawer"
      className="absolute inset-y-0 right-0 z-20 flex w-full max-w-[300px] flex-col border-l border-border bg-card/95 shadow-2xl backdrop-blur"
    >
      <div className="flex items-start justify-between gap-2 border-b border-border p-3">
        <div className="min-w-0">
          <div className="section-label">Component</div>
          <div className="truncate font-display text-base font-semibold">{p.label}</div>
        </div>
        <div className="flex items-center gap-1">
          {p.editMode && (
            <button
              type="button"
              onClick={p.onDelete}
              className="grid h-7 w-7 place-items-center rounded-md border border-danger/40 text-danger hover:bg-danger/10"
              aria-label="Delete node"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
          <button type="button" onClick={p.onClose} className="grid h-7 w-7 place-items-center rounded-md border border-border hover:bg-muted" aria-label="Close drawer">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="scrollbar-thin flex-1 space-y-4 overflow-y-auto p-3">
        <section>
          <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Findings ({p.findings.length})</h4>
          {p.findings.length === 0 && <p className="text-xs text-muted-foreground">No findings mapped to this component.</p>}
          <div className="space-y-1.5">
            {p.findings.map((f) => (
              <div key={f.id} className="rounded-lg border border-border bg-background/40 p-2">
                <div className="flex items-center gap-1.5">
                  <AgentAvatar k={f.agent} size={18} />
                  <span className={cn("rounded px-1.5 py-0.5 text-[10px]", SEVERITY_META[f.severity].color)}>{SEVERITY_META[f.severity].label}</span>
                </div>
                <div className="mt-1 text-xs font-medium leading-snug">{f.title}</div>
                <p className="mt-0.5 line-clamp-2 text-[11px] text-muted-foreground">{f.recommendation}</p>
              </div>
            ))}
          </div>
        </section>

        <section>
          <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Agent conversation ({p.messages.length})</h4>
          {p.messages.length === 0 && <p className="text-xs text-muted-foreground">No agent messages mention this component yet.</p>}
          <div className="space-y-1.5">
            {p.messages.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => p.onSelectMessage?.(m)}
                className="block w-full rounded-lg border-l-2 bg-background/40 p-2 text-left hover:bg-muted/40"
                style={{ borderLeftColor: actor(m.sender).color }}
              >
                <div className="flex items-center gap-1.5 text-[10px]">
                  <span className="font-semibold" style={{ color: actor(m.sender).color }}>{actor(m.sender).label}</span>
                  <span className={cn("rounded border px-1 py-px", TYPE_META[m.type].cls)}>{TYPE_META[m.type].label}</span>
                  <span className="ml-auto text-muted-foreground">#{m.seq}</span>
                </div>
                <p className="mt-1 line-clamp-3 text-[11px] leading-snug text-foreground/90">{m.content}</p>
              </button>
            ))}
          </div>
        </section>

        <section>
          <h4 className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            <ArrowDownToLine className="h-3 w-3" /> Blast radius, downstream ({p.downstream.length})
          </h4>
          <Chips items={p.downstream} onJump={p.onJump} empty="Nothing depends on this component." />
          <h4 className="mb-1.5 mt-3 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            <ArrowUpFromLine className="h-3 w-3" /> Upstream dependencies ({p.upstream.length})
          </h4>
          <Chips items={p.upstream} onJump={p.onJump} empty="No upstream dependencies." />
        </section>
      </div>
    </aside>
  );
}
