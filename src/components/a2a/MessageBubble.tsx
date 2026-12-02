import { motion } from "framer-motion";
import { CornerDownRight, Network } from "lucide-react";
import type { A2AMessage } from "@/lib/types";
import { actor } from "./meta-data";
import { AgentAvatar } from "./meta";
import { TYPE_META, formatDelta, deltaTone } from "./logic";
import { cn } from "@/lib/utils";

type Props = {
  msg: A2AMessage;
  replyTo: A2AMessage | null;
  active: boolean;
  nodeLabel: (id: string) => string;
  onSelect: (m: A2AMessage) => void;
  onNodeHover: (ids: string[]) => void;
  onNodeClick: (id: string) => void;
};

export function MessageBubble({ msg, replyTo, active, nodeLabel, onSelect, onNodeHover, onNodeClick }: Props) {
  const a = actor(msg.sender);
  const isUser = msg.sender === "user";
  const isMediator = msg.sender === "mediator";
  const deltas = msg.score_delta ? Object.entries(msg.score_delta) : [];
  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className={cn("flex gap-3", isUser && "flex-row-reverse")}
      data-testid={`msg-${msg.seq}`}
    >
      <AgentAvatar k={msg.sender} size={34} />
      <div className={cn("min-w-0 max-w-[88%] flex-1", isUser && "flex flex-col items-end")}>
        <div className={cn("mb-1 flex flex-wrap items-center gap-1.5 text-[11px]", isUser && "flex-row-reverse")}>
          <span className="font-semibold" style={{ color: a.color }}>{a.label}</span>
          <span className="text-muted-foreground">
            {msg.recipient === "all" ? "to everyone" : `to ${actor(msg.recipient).label}`}
          </span>
          <span className={cn("rounded border px-1.5 py-px text-[10px] font-medium", TYPE_META[msg.type].cls)}>
            {TYPE_META[msg.type].label}
          </span>
          <span className="text-muted-foreground/70">#{msg.seq}</span>
        </div>
        <button
          type="button"
          onClick={() => onSelect(msg)}
          className={cn(
            "block w-full rounded-xl border px-3.5 py-2.5 text-left text-sm leading-relaxed transition-all",
            isUser ? "border-primary/40 bg-primary/10" : isMediator ? "border-orange-500/30 bg-orange-500/5" : "border-border bg-card hover:border-primary/30",
            active && "ring-2 ring-primary/60",
          )}
          style={!isUser ? { borderLeftColor: a.color, borderLeftWidth: 3 } : undefined}
        >
          {replyTo && (
            <span
              className="mb-2 flex items-start gap-1.5 rounded-md bg-muted/40 px-2 py-1 text-[11px] text-muted-foreground"
              style={{ borderLeft: `2px solid ${actor(replyTo.sender).color}` }}
            >
              <CornerDownRight className="mt-0.5 h-3 w-3 shrink-0" />
              <span className="line-clamp-2">
                <b style={{ color: actor(replyTo.sender).color }}>{actor(replyTo.sender).label}</b>: {replyTo.content}
              </span>
            </span>
          )}
          {msg.content}
        </button>
        {(msg.node_ids.length > 0 || deltas.length > 0) && (
          <div className={cn("mt-1.5 flex flex-wrap items-center gap-1.5", isUser && "justify-end")}>
            {msg.node_ids.map((id) => (
              <button
                key={id}
                type="button"
                onMouseEnter={() => onNodeHover([id])}
                onMouseLeave={() => onNodeHover([])}
                onFocus={() => onNodeHover([id])}
                onBlur={() => onNodeHover([])}
                onClick={() => onNodeClick(id)}
                className="inline-flex items-center gap-1 rounded-md border border-border bg-background/60 px-1.5 py-0.5 text-[11px] text-muted-foreground transition-colors hover:border-primary/60 hover:text-foreground"
              >
                <Network className="h-3 w-3" /> {nodeLabel(id)}
              </button>
            ))}
            {deltas.map(([k, v]) => (
              <span
                key={k}
                className={cn(
                  "rounded-md px-1.5 py-0.5 text-[11px] font-semibold tabular-nums",
                  deltaTone(v) === "up" && "bg-success/10 text-success",
                  deltaTone(v) === "down" && "bg-danger/10 text-danger",
                  deltaTone(v) === "flat" && "bg-muted text-muted-foreground",
                )}
              >
                {actor(k).label} {formatDelta(v)}
              </span>
            ))}
          </div>
        )}
      </div>
    </motion.div>
  );
}
