import type { A2AMessage, A2AMessageType } from "@/lib/types";

/** "+3", "−2" (true minus), "±0". */
export function formatDelta(n: number): string {
  if (n > 0) return `+${n}`;
  if (n < 0) return `−${Math.abs(n)}`;
  return "±0";
}

export function deltaTone(n: number): "up" | "down" | "flat" {
  return n > 0 ? "up" : n < 0 ? "down" : "flat";
}

/** "74 -> 78" style transition text. */
export function formatTransition(before: number | undefined, after: number | undefined): string {
  return `${before ?? "—"} → ${after ?? "—"}`;
}

/** Messages up to and including the given count (replay cursor). */
export function visibleMessages(messages: A2AMessage[], count: number): A2AMessage[] {
  return [...messages].sort((a, b) => a.seq - b.seq).slice(0, Math.max(0, count));
}

/** Sum of score_delta from visible messages, per agent (running deltas during replay). */
export function runningDeltas(messages: A2AMessage[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const m of messages) {
    if (!m.score_delta) continue;
    for (const [k, v] of Object.entries(m.score_delta)) out[k] = (out[k] ?? 0) + v;
  }
  return out;
}

/** The message this one is most plausibly replying to (nearest earlier message from the addressee). */
export function findReplyTarget(messages: A2AMessage[], msg: A2AMessage): A2AMessage | null {
  if (msg.recipient === "all") return null;
  const earlier = messages.filter((m) => m.seq < msg.seq).sort((a, b) => b.seq - a.seq);
  return earlier.find((m) => m.sender === msg.recipient) ?? null;
}

export const TYPE_META: Record<A2AMessageType, { label: string; cls: string }> = {
  claim: { label: "Claim", cls: "bg-sky-500/10 text-sky-400 border-sky-500/30" },
  challenge: { label: "Challenge", cls: "bg-rose-500/10 text-rose-400 border-rose-500/30" },
  support: { label: "Support", cls: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30" },
  request_evidence: { label: "Needs evidence", cls: "bg-amber-500/10 text-amber-400 border-amber-500/30" },
  revise_score: { label: "Score revised", cls: "bg-violet-500/10 text-violet-400 border-violet-500/30" },
  concede: { label: "Concedes", cls: "bg-teal-500/10 text-teal-400 border-teal-500/30" },
  question: { label: "Asks you", cls: "bg-primary/10 text-primary border-primary/40" },
  answer: { label: "Your answer", cls: "bg-primary/10 text-primary border-primary/40" },
  verdict: { label: "Verdict", cls: "bg-fuchsia-500/10 text-fuchsia-400 border-fuchsia-500/30" },
};
