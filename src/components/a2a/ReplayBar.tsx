import { Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { cn } from "@/lib/utils";

export function ReplayBar({
  total, cursor, playing, onCursor, onToggle,
}: {
  total: number;
  cursor: number;
  playing: boolean;
  onCursor: (n: number) => void;
  onToggle: () => void;
}) {
  const btn = "grid h-8 w-8 place-items-center rounded-md border border-border bg-background/60 transition-colors hover:border-primary/50 disabled:opacity-40";
  return (
    <div className="flex items-center gap-2 rounded-xl border border-border bg-card/90 px-3 py-2 backdrop-blur" data-testid="replay-bar">
      <button type="button" className={btn} onClick={() => onCursor(Math.max(0, cursor - 1))} disabled={cursor <= 0} aria-label="Previous message">
        <SkipBack className="h-3.5 w-3.5" />
      </button>
      <button
        type="button"
        onClick={onToggle}
        disabled={total === 0}
        aria-label={playing ? "Pause replay" : "Play replay"}
        className={cn(btn, "w-9 border-primary/50 text-primary")}
      >
        {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
      </button>
      <button type="button" className={btn} onClick={() => onCursor(Math.min(total, cursor + 1))} disabled={cursor >= total} aria-label="Next message">
        <SkipForward className="h-3.5 w-3.5" />
      </button>
      <input
        type="range"
        min={0}
        max={total}
        value={cursor}
        onChange={(e) => onCursor(Number(e.target.value))}
        aria-label="Replay position"
        className="h-1.5 min-w-0 flex-1 cursor-pointer accent-[hsl(var(--primary))]"
        disabled={total === 0}
      />
      <span className="w-14 shrink-0 text-right text-[11px] tabular-nums text-muted-foreground">{cursor} / {total}</span>
    </div>
  );
}
