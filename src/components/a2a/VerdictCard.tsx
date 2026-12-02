import { motion } from "framer-motion";
import { CheckCircle2, Gavel, Swords } from "lucide-react";
import type { A2AVerdict } from "@/lib/types";
import { actor } from "./meta-data";
import { scoreColor } from "@/lib/types";
import { cn } from "@/lib/utils";

export function VerdictCard({ verdict }: { verdict: A2AVerdict }) {
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="spotlight rounded-2xl border border-orange-500/30 bg-card p-5" data-testid="verdict-card">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="grid h-9 w-9 place-items-center rounded-lg bg-orange-500/10 text-orange-400"><Gavel className="h-4.5 w-4.5" /></span>
          <div>
            <div className="section-label">Mediator verdict</div>
            <div className="text-xs text-muted-foreground">After the agents' debate</div>
          </div>
        </div>
        <div className="text-right">
          <div className={cn("font-display text-3xl font-semibold leading-none tabular-nums", scoreColor(verdict.final_score))}>{verdict.final_score}</div>
          <div className="mt-1 text-[10px] uppercase tracking-wider text-muted-foreground">Final score</div>
        </div>
      </div>
      <p className="mt-3 text-sm leading-relaxed">{verdict.summary}</p>
      {verdict.agreements.length > 0 && (
        <div className="mt-4">
          <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Agreements</h4>
          <ul className="space-y-1.5">
            {verdict.agreements.map((a, i) => (
              <li key={i} className="flex gap-2 text-xs leading-relaxed"><CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success" />{a}</li>
            ))}
          </ul>
        </div>
      )}
      {verdict.tensions.length > 0 && (
        <div className="mt-4">
          <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Tensions</h4>
          <div className="space-y-2">
            {verdict.tensions.map((t, i) => (
              <div key={i} className="rounded-lg border border-border bg-background/40 p-2.5">
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <Swords className="h-3 w-3 text-muted-foreground" />
                  <span className="font-semibold" style={{ color: actor(t.between[0]).color }}>{actor(t.between[0]).label}</span>
                  <span className="text-muted-foreground">vs</span>
                  <span className="font-semibold" style={{ color: actor(t.between[1]).color }}>{actor(t.between[1]).label}</span>
                  <span className="text-muted-foreground">· {t.topic}</span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{t.resolution}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </motion.div>
  );
}
