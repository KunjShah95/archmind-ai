import type { A2AMessage, Severity } from "@/lib/types";

export type GEdge = { id?: string; source: string; target: string };
export type GFinding = { id: string; node_id?: string | null; severity: Severity; agent: string };

export const SEVERITY_RANK: Record<Severity, number> = { low: 1, medium: 2, high: 3, critical: 4 };

/** Breadth-first walk; returns visited ids excluding the start node. */
function walk(start: string, adj: Map<string, string[]>): string[] {
  const seen = new Set<string>([start]);
  const out: string[] = [];
  const queue = [start];
  while (queue.length) {
    const cur = queue.shift()!;
    for (const nxt of adj.get(cur) ?? []) {
      if (seen.has(nxt)) continue;
      seen.add(nxt);
      out.push(nxt);
      queue.push(nxt);
    }
  }
  return out;
}

/** Everything that (transitively) depends on `nodeId` (downstream) and everything it depends on (upstream). */
export function blastRadius(nodeId: string, edges: GEdge[]) {
  const down = new Map<string, string[]>();
  const up = new Map<string, string[]>();
  for (const e of edges) {
    down.set(e.source, [...(down.get(e.source) ?? []), e.target]);
    up.set(e.target, [...(up.get(e.target) ?? []), e.source]);
  }
  return { downstream: walk(nodeId, down), upstream: walk(nodeId, up) };
}

/** Messages that reference a node. */
export function messagesForNode(messages: A2AMessage[], nodeId: string): A2AMessage[] {
  return messages.filter((m) => m.node_ids.includes(nodeId));
}

/** Node ids a message (or set of messages) refers to, deduped, keeping only ids present on the map. */
export function highlightedNodeIds(messages: A2AMessage[], validIds?: Set<string>): string[] {
  const out = new Set<string>();
  for (const m of messages) for (const id of m.node_ids) if (!validIds || validIds.has(id)) out.add(id);
  return [...out];
}

/** How many messages touch each node (drives the "conversation" overlay). */
export function activityByNode(messages: A2AMessage[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const m of messages) for (const id of new Set(m.node_ids)) out[id] = (out[id] ?? 0) + 1;
  return out;
}

export function worstSeverityByNode(findings: GFinding[]): Record<string, Severity> {
  const out: Record<string, Severity> = {};
  for (const f of findings) {
    if (!f.node_id) continue;
    const cur = out[f.node_id];
    if (!cur || SEVERITY_RANK[f.severity] > SEVERITY_RANK[cur]) out[f.node_id] = f.severity;
  }
  return out;
}

/** Edges that point toward any of the target nodes (used for message pulses). Falls back to outgoing edges. */
export function pulseEdgeIds(edges: GEdge[], targets: string[]): Set<string> {
  const t = new Set(targets);
  const ids = new Set<string>();
  edges.forEach((e, i) => {
    if (t.has(e.target)) ids.add(e.id || `e${i}`);
  });
  if (ids.size === 0) {
    edges.forEach((e, i) => {
      if (t.has(e.source)) ids.add(e.id || `e${i}`);
    });
  }
  return ids;
}

/** Nodes whose neighbourhood changed between two graphs (added/removed nodes and edge endpoints). */
export function diffGraph(
  before: { nodes: { id: string }[]; edges: GEdge[] },
  after: { nodes: { id: string }[]; edges: GEdge[] },
): string[] {
  const changed = new Set<string>();
  const b = new Set(before.nodes.map((n) => n.id));
  const a = new Set(after.nodes.map((n) => n.id));
  for (const id of a) if (!b.has(id)) changed.add(id);
  for (const id of b) if (!a.has(id)) changed.add(id);
  const key = (e: GEdge) => `${e.source}->${e.target}`;
  const be = new Set(before.edges.map(key));
  const ae = new Set(after.edges.map(key));
  for (const e of after.edges) if (!be.has(key(e))) { changed.add(e.source); changed.add(e.target); }
  for (const e of before.edges) if (!ae.has(key(e))) { changed.add(e.source); changed.add(e.target); }
  return [...changed];
}
