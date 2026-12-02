import { describe, it, expect } from "vitest";
import {
  activityByNode, blastRadius, diffGraph, highlightedNodeIds, messagesForNode, pulseEdgeIds, worstSeverityByNode,
} from "@/components/map/graph";
import {
  deltaTone, findReplyTarget, formatDelta, formatTransition, runningDeltas, visibleMessages,
} from "@/components/a2a/logic";
import type { A2AMessage } from "@/lib/types";

const edges = [
  { id: "1", source: "lb", target: "api" },
  { id: "2", source: "api", target: "orders" },
  { id: "3", source: "orders", target: "db" },
  { id: "4", source: "api", target: "cache" },
  { id: "5", source: "db", target: "lb" }, // cycle must not loop forever
];

const msg = (seq: number, over: Partial<A2AMessage> = {}): A2AMessage => ({
  id: `m${seq}`, seq, round: 1, sender: "security", recipient: "all", type: "claim",
  content: `msg ${seq}`, node_ids: [], score_delta: null, created_at: "", ...over,
});

describe("blastRadius", () => {
  it("computes downstream and upstream transitively and survives cycles", () => {
    const r = blastRadius("api", edges);
    expect(r.downstream.sort()).toEqual(["cache", "db", "lb", "orders"].sort());
    expect(r.upstream.sort()).toEqual(["db", "lb", "orders"].sort());
    expect(r.downstream).not.toContain("api");
  });
  it("returns empty sets for isolated nodes", () => {
    expect(blastRadius("x", edges)).toEqual({ downstream: [], upstream: [] });
  });
  it("handles a leaf", () => {
    const r = blastRadius("cache", edges.slice(0, 4));
    expect(r.downstream).toEqual([]);
    expect(r.upstream.sort()).toEqual(["api", "lb"]);
  });
});

describe("message -> node highlighting", () => {
  const ms = [msg(1, { node_ids: ["db"] }), msg(2, { node_ids: ["db", "api"] }), msg(3)];
  it("finds messages for a node", () => {
    expect(messagesForNode(ms, "db").map((m) => m.seq)).toEqual([1, 2]);
  });
  it("dedupes highlighted ids and filters unknown nodes", () => {
    expect(highlightedNodeIds(ms).sort()).toEqual(["api", "db"]);
    expect(highlightedNodeIds(ms, new Set(["db"]))).toEqual(["db"]);
  });
  it("counts activity per node", () => {
    expect(activityByNode(ms)).toEqual({ db: 2, api: 1 });
  });
  it("pulses edges pointing at highlighted nodes, falling back to outgoing", () => {
    expect([...pulseEdgeIds(edges, ["db"])]).toEqual(["3"]);
    expect([...pulseEdgeIds(edges.slice(0, 4), ["lb"])]).toEqual(["1"]);
  });
  it("tracks worst severity per node", () => {
    const s = worstSeverityByNode([
      { id: "a", node_id: "db", severity: "low", agent: "x" },
      { id: "b", node_id: "db", severity: "critical", agent: "x" },
      { id: "c", node_id: null, severity: "high", agent: "x" },
    ]);
    expect(s).toEqual({ db: "critical" });
  });
});

describe("diffGraph", () => {
  const before = { nodes: [{ id: "a" }, { id: "b" }], edges: [{ source: "a", target: "b" }] };
  it("is empty when unchanged", () => expect(diffGraph(before, before)).toEqual([]));
  it("flags added nodes and new edge endpoints", () => {
    const after = { nodes: [{ id: "a" }, { id: "b" }, { id: "c" }], edges: [{ source: "a", target: "b" }, { source: "b", target: "c" }] };
    expect(diffGraph(before, after).sort()).toEqual(["b", "c"]);
  });
  it("flags removed nodes and their neighbours", () => {
    const after = { nodes: [{ id: "a" }], edges: [] };
    expect(diffGraph(before, after).sort()).toEqual(["a", "b"]);
  });
});

describe("delta formatting", () => {
  it("formats signs", () => {
    expect(formatDelta(3)).toBe("+3");
    expect(formatDelta(-4)).toBe("−4");
    expect(formatDelta(0)).toBe("±0");
  });
  it("tones", () => {
    expect([deltaTone(1), deltaTone(-1), deltaTone(0)]).toEqual(["up", "down", "flat"]);
  });
  it("transition text", () => {
    expect(formatTransition(74, 78)).toBe("74 → 78");
    expect(formatTransition(undefined, 5)).toBe("— → 5");
  });
  it("sums running deltas", () => {
    const ms = [msg(1, { score_delta: { cost: -3 } }), msg(2, { score_delta: { cost: 1, security: 2 } }), msg(3)];
    expect(runningDeltas(ms)).toEqual({ cost: -2, security: 2 });
  });
});

describe("replay helpers", () => {
  const ms = [msg(3), msg(1), msg(2)];
  it("returns the first n messages ordered by seq", () => {
    expect(visibleMessages(ms, 2).map((m) => m.seq)).toEqual([1, 2]);
    expect(visibleMessages(ms, 0)).toEqual([]);
  });
  it("links a reply to the addressee's latest earlier message", () => {
    const all = [msg(1, { sender: "reliability" }), msg(2, { sender: "cost" }), msg(3, { sender: "reliability" }), msg(4, { sender: "cost", recipient: "reliability" })];
    expect(findReplyTarget(all, all[3])?.seq).toBe(3);
    expect(findReplyTarget(all, all[0])).toBeNull();
    expect(findReplyTarget(all, msg(5, { recipient: "all" }))).toBeNull();
  });
});
