import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ArrowRight, X } from "lucide-react";
import type { ReanalyzeResult } from "@/lib/types";
import { actor } from "@/components/a2a/meta-data";
import { AgentAvatar } from "@/components/a2a/meta";
import { deltaTone, formatDelta } from "@/components/a2a/logic";
import { cn } from "@/lib/utils";

/** Counts from `from` to `to` over `ms`. */
export function CountUp({ from, to, ms = 900 }: { from: number; to: number; ms?: number }) {
  const [v, setV] = useState(from);
  useEffect(() => {
    let raf = 0;
    const start = performance.now();
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / ms);
      const eased = 1 - Math.pow(1 - p, 3);
      setV(Math.round(from + (to - from) * eased));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [from, to, ms]);
  return <>{v}</>;
}

export function ReanalyzeDiff({ result, onClose }: { result: ReanalyzeResult; onClose: () => void }) {
  const keys = Array.from(new Set([...Object.keys(result.previous_scores), ...Object.keys(result.scores)]));
  const rerun = new Set(result.agents_rerun);
  return (
    <div className="border-t border-border bg-card/80 p-3" data-testid="reanalyze-diff">
      <div className="mb-2 flex items-center justify-between">
        <div className="text-xs font-medium">
          Before / after <span className="text-muted-foreground">· {result.agents_rerun.length} agents re-run</span>
        </div>
        <button type="button" onClick={onClose} className="text-muted-foreground hover:text-foreground" aria-label="Close diff">
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
      <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 lg:grid-cols-4">
        {keys.map((k) => {
          const before = result.previous_scores[k] ?? 0;
          const after = result.scores[k] ?? before;
          const d = after - before;
          const tone = deltaTone(d);
          const a = actor(k);
          return (
            <div key={k} className={cn("rounded-lg border border-border bg-background/40 p-2", !rerun.has(k) && "opacity-50")}>
              <div className="flex items-center gap-1.5">
                <AgentAvatar k={k} size={20} />
                <span className="truncate text-[11px] font-medium">{a.label}</span>
                {rerun.has(k) && (
                  <span
                    className={cn(
                      "ml-auto rounded px-1.5 py-0.5 text-[10px] font-semibold tabular-nums",
                      tone === "up" && "bg-success/10 text-success",
                      tone === "down" && "bg-danger/10 text-danger",
                      tone === "flat" && "bg-muted text-muted-foreground",
                    )}
                  >
                    {formatDelta(d)}
                  </span>
                )}
              </div>
              <div className="mt-1.5 flex items-center gap-1.5 font-display text-sm tabular-nums">
                <span className="text-muted-foreground">{before}</span>
                <ArrowRight className="h-3 w-3 text-muted-foreground" />
                <span className="font-semibold"><CountUp from={before} to={after} /></span>
              </div>
              <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-muted">
                <motion.div
                  className="h-full rounded-full"
                  style={{ background: a.color }}
                  initial={{ width: `${before}%` }}
                  animate={{ width: `${after}%` }}
                  transition={{ duration: 0.9, ease: "easeOut" }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
