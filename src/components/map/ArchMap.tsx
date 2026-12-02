import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import ReactFlow, {
  Background, BaseEdge, Controls, Handle, MarkerType, MiniMap, Position,
  addEdge, applyEdgeChanges, applyNodeChanges, getBezierPath,
} from "reactflow";
import type { Connection, ReactFlowInstance, EdgeChange, EdgeProps, Node, NodeChange, NodeProps } from "reactflow";
import "reactflow/dist/style.css";
import { useMutation } from "@tanstack/react-query";
import { Loader2, MessageSquare, Pencil, Plus, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { A2AMessage, ReanalyzeResult, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";
import { NodeDrawer } from "./NodeDrawer";
import type { DrawerFinding } from "./NodeDrawer";
import { ReanalyzeDiff } from "./ReanalyzeDiff";
import {
  activityByNode, blastRadius, diffGraph, messagesForNode, pulseEdgeIds, worstSeverityByNode,
} from "./graph";

export type MapNode = { id: string; position: { x: number; y: number }; data: { label: string } };
export type MapEdge = { id?: string; source: string; target: string };
export type OverlayMode = "severity" | "conversation" | "blast";

const SEV_COLOR: Record<Severity, string> = {
  critical: "#ef4444",
  high: "#fb923c",
  medium: "#fbbf24",
  low: "#94a3b8",
};

type ArchNodeData = {
  label: string;
  overlay: OverlayMode;
  severity?: Severity;
  activity: number;
  maxActivity: number;
  blast: "self" | "down" | "up" | null;
  hasBlastSelection: boolean;
  highlighted: boolean;
  edited: boolean;
};

const ArchNode = memo(function ArchNode({ data, selected }: NodeProps<ArchNodeData>) {
  let border = "hsl(var(--border))";
  let glow = "none";
  let opacity = 1;
  if (data.overlay === "severity" && data.severity) {
    border = SEV_COLOR[data.severity];
    glow = data.severity === "low" ? "none" : `0 0 0 3px ${border}33, 0 0 18px ${border}55`;
  } else if (data.overlay === "conversation" && data.activity > 0) {
    const t = data.activity / Math.max(1, data.maxActivity);
    border = `hsl(var(--primary) / ${0.45 + 0.55 * t})`;
    glow = `0 0 ${8 + 18 * t}px hsl(var(--primary) / ${0.2 + 0.4 * t})`;
  } else if (data.overlay === "blast" && data.hasBlastSelection) {
    if (data.blast === "self") { border = "#ef4444"; glow = "0 0 0 3px #ef444440, 0 0 22px #ef444466"; }
    else if (data.blast === "down") { border = "#fb923c"; glow = "0 0 0 2px #fb923c33, 0 0 14px #fb923c44"; }
    else if (data.blast === "up") { border = "#38bdf8"; glow = "0 0 0 2px #38bdf833"; }
    else opacity = 0.35;
  }
  if (selected) glow = `0 0 0 3px hsl(var(--primary) / 0.45), ${glow === "none" ? "0 0 0 0 transparent" : glow}`;
  return (
    <div
      className={cn(
        "relative w-[150px] rounded-lg bg-card px-3 py-2 text-xs font-medium text-foreground transition-all duration-300",
        data.highlighted && "animate-pulse",
      )}
      style={{ border: `1.5px solid ${border}`, boxShadow: glow, opacity }}
      data-testid={`arch-node-${data.label}`}
    >
      <Handle type="target" position={Position.Left} className="!h-2 !w-2 !border-border !bg-primary" />
      <div className="truncate">{data.label}</div>
      {data.overlay === "conversation" && data.activity > 0 && (
        <span className="absolute -right-2 -top-2 inline-flex items-center gap-0.5 rounded-full bg-primary px-1.5 py-0.5 text-[9px] font-semibold text-primary-foreground">
          <MessageSquare className="h-2.5 w-2.5" /> {data.activity}
        </span>
      )}
      {data.edited && <span className="absolute -left-1 -top-1 h-2.5 w-2.5 rounded-full bg-warning ring-2 ring-card" title="Changed" />}
      {data.highlighted && (
        <span className="pointer-events-none absolute -inset-1 rounded-xl border-2 border-primary/70" />
      )}
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !border-border !bg-primary" />
    </div>
  );
});

const PulseEdge = memo(function PulseEdge(p: EdgeProps<{ pulse?: boolean }>) {
  const [path] = getBezierPath(p);
  return (
    <>
      <BaseEdge
        id={p.id}
        path={path}
        markerEnd={p.markerEnd}
        style={{
          stroke: p.data?.pulse ? "hsl(var(--primary))" : "hsl(var(--primary) / 0.45)",
          strokeWidth: p.data?.pulse ? 2.4 : 1.5,
        }}
      />
      {p.data?.pulse && (
        <>
          <circle r="5" fill="hsl(var(--primary))" data-testid="edge-pulse">
            <animateMotion dur="1.4s" repeatCount="indefinite" path={path} />
          </circle>
          <circle r="9" fill="hsl(var(--primary) / 0.25)">
            <animateMotion dur="1.4s" repeatCount="indefinite" path={path} />
          </circle>
        </>
      )}
    </>
  );
});

const nodeTypes = { arch: ArchNode };
const edgeTypes = { pulse: PulseEdge };

export type ArchMapProps = {
  analysisId: string;
  nodes: MapNode[];
  edges: MapEdge[];
  findings: Array<DrawerFinding & { node_id?: string | null }>;
  messages?: A2AMessage[];
  /** Node ids to light up and pulse edges toward (e.g. the replayed message). */
  highlightNodeIds?: string[];
  selectedNodeId?: string | null;
  onSelectNode?: (id: string | null) => void;
  onSelectMessage?: (m: A2AMessage) => void;
  onReanalyzed?: (r: ReanalyzeResult) => void;
  defaultOverlay?: OverlayMode;
  className?: string;
  heightClass?: string;
  showMiniMap?: boolean;
};

const sig = (n: MapNode[], e: MapEdge[]) =>
  JSON.stringify([n.map((x) => x.id), e.map((x) => `${x.source}>${x.target}`)]);

export function ArchMap(props: ArchMapProps) {
  const {
    analysisId, nodes: baseNodes, edges: baseEdges, findings, messages = [], highlightNodeIds = [],
    defaultOverlay = "severity", heightClass = "h-[520px]", showMiniMap = true,
  } = props;

  const [rawNodes, setRawNodes] = useState<Node[]>(() => baseNodes.map((n) => ({ ...n, type: "arch" })));
  const [rawEdges, setRawEdges] = useState<MapEdge[]>(() => baseEdges.map((e, i) => ({ ...e, id: e.id || `e${i}` })));
  const [overlay, setOverlay] = useState<OverlayMode>(defaultOverlay);
  const [editMode, setEditMode] = useState(false);
  const [internalSel, setInternalSel] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [newLabel, setNewLabel] = useState("");
  const [result, setResult] = useState<ReanalyzeResult | null>(null);

  const rfRef = useRef<ReactFlowInstance | null>(null);
  const selectedId = props.selectedNodeId !== undefined ? props.selectedNodeId : internalSel;
  const select = useCallback((id: string | null) => {
    setInternalSel(id);
    props.onSelectNode?.(id);
  }, [props]);

  // Reset local edits when the upstream graph changes (new analysis / refetch with different structure).
  const baseSig = sig(baseNodes, baseEdges);
  const lastSig = useRef(baseSig);
  useEffect(() => {
    if (lastSig.current === baseSig) return;
    lastSig.current = baseSig;
    setRawNodes(baseNodes.map((n) => ({ ...n, type: "arch" })));
    setRawEdges(baseEdges.map((e, i) => ({ ...e, id: e.id || `e${i}` })));
    setResult(null);
  }, [baseSig, baseNodes, baseEdges]);

  // Pan the selected node into the visible part of the canvas (left of the drawer).
  useEffect(() => {
    const inst = rfRef.current;
    const n = selectedId ? rawNodes.find((x) => x.id === selectedId) : null;
    if (!inst || !n) return;
    const zoom = Math.max(inst.getZoom(), 0.75);
    inst.setCenter(n.position.x + 75 + 150 / zoom, n.position.y + 20, { zoom, duration: 450 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  const changedIds = useMemo(
    () => diffGraph(
      { nodes: baseNodes, edges: baseEdges },
      { nodes: rawNodes, edges: rawEdges },
    ),
    [baseNodes, baseEdges, rawNodes, rawEdges],
  );

  const sevByNode = useMemo(() => worstSeverityByNode(findings), [findings]);
  const activity = useMemo(() => activityByNode(messages), [messages]);
  const maxActivity = useMemo(() => Math.max(1, ...Object.values(activity)), [activity]);
  const blast = useMemo(
    () => (selectedId ? blastRadius(selectedId, rawEdges) : { upstream: [], downstream: [] }),
    [selectedId, rawEdges],
  );
  const labelOf = useCallback((id: string) => String(rawNodes.find((n) => n.id === id)?.data?.label ?? id), [rawNodes]);

  const displayNodes = useMemo<Node<ArchNodeData>[]>(() => {
    const hl = new Set(highlightNodeIds);
    const down = new Set(blast.downstream);
    const up = new Set(blast.upstream);
    return rawNodes.map((n) => ({
      ...n,
      type: "arch",
      selected: n.id === selectedId,
      data: {
        label: String(n.data?.label ?? n.id),
        overlay,
        severity: sevByNode[n.id],
        activity: activity[n.id] ?? 0,
        maxActivity,
        blast: n.id === selectedId ? "self" : down.has(n.id) ? "down" : up.has(n.id) ? "up" : null,
        hasBlastSelection: Boolean(selectedId),
        highlighted: hl.has(n.id),
        edited: changedIds.includes(n.id),
      },
    }));
  }, [rawNodes, overlay, sevByNode, activity, maxActivity, blast, selectedId, highlightNodeIds, changedIds]);

  const displayEdges = useMemo(() => {
    const pulse = highlightNodeIds.length ? pulseEdgeIds(rawEdges, highlightNodeIds) : new Set<string>();
    return rawEdges.map((e, i) => ({
      ...e,
      id: e.id || `e${i}`,
      type: "pulse",
      data: { pulse: pulse.has(e.id || `e${i}`) },
      markerEnd: { type: MarkerType.ArrowClosed, color: "hsl(var(--primary))" },
    }));
  }, [rawEdges, highlightNodeIds]);

  const onNodesChange = useCallback((c: NodeChange[]) => setRawNodes((ns) => applyNodeChanges(c, ns)), []);
  const onEdgesChange = useCallback((c: EdgeChange[]) => {
    setRawEdges((es) => applyEdgeChanges(c, es as never) as unknown as MapEdge[]);
  }, []);
  const onConnect = useCallback((c: Connection) => {
    if (!c.source || !c.target || c.source === c.target) return;
    setRawEdges((es) =>
      es.some((e) => e.source === c.source && e.target === c.target)
        ? es
        : (addEdge({ ...c, id: `e-${c.source}-${c.target}` }, es as never) as unknown as MapEdge[]),
    );
  }, []);

  const addNode = () => {
    const label = newLabel.trim();
    if (!label) return;
    const id = `n-${Date.now().toString(36)}`;
    const maxX = Math.max(0, ...rawNodes.map((n) => n.position.x));
    setRawNodes((ns) => [...ns, { id, type: "arch", position: { x: maxX + 40, y: 60 + ns.length * 12 }, data: { label } }]);
    setNewLabel("");
    setAdding(false);
    select(id);
  };

  const deleteNode = (id: string) => {
    setRawNodes((ns) => ns.filter((n) => n.id !== id));
    setRawEdges((es) => es.filter((e) => e.source !== id && e.target !== id));
    select(null);
  };

  const reanalyze = useMutation({
    mutationFn: () =>
      api.reanalyze(analysisId, {
        nodes: rawNodes.map((n) => ({ id: n.id, position: n.position, data: { label: String(n.data?.label ?? n.id) } })),
        edges: rawEdges.map((e, i) => ({ id: e.id || `e${i}`, source: e.source, target: e.target })),
        changed_node_ids: changedIds,
      }),
    onSuccess: (r) => {
      setResult(r);
      props.onReanalyzed?.(r);
      toast.success(`Re-analyzed with ${r.agents_rerun.length} agents`);
    },
    onError: () => toast.error("Re-analysis failed"),
  });

  const drawerFindings = useMemo(
    () => (selectedId ? findings.filter((f) => f.node_id === selectedId) : []),
    [findings, selectedId],
  );
  const drawerMessages = useMemo(() => (selectedId ? messagesForNode(messages, selectedId) : []), [messages, selectedId]);

  const OVERLAYS: Array<[OverlayMode, string]> = [["severity", "Severity"], ["conversation", "Conversation"], ["blast", "Blast radius"]];

  return (
    <div className={cn("flex flex-col overflow-hidden rounded-xl border border-border bg-card", props.className)}>
      <div className="flex flex-wrap items-center gap-2 border-b border-border px-3 py-2">
        <div className="inline-flex rounded-lg border border-border bg-background/50 p-0.5" role="group" aria-label="Overlay mode">
          {OVERLAYS.map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setOverlay(k)}
              aria-pressed={overlay === k}
              className={cn(
                "rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors",
                overlay === k ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setEditMode((v) => !v)}
          aria-pressed={editMode}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition-colors",
            editMode ? "border-primary/60 bg-primary/10 text-primary" : "border-border text-muted-foreground hover:text-foreground",
          )}
        >
          <Pencil className="h-3 w-3" /> Edit {editMode ? "on" : "off"}
        </button>
        {editMode && (
          adding ? (
            <form onSubmit={(e) => { e.preventDefault(); addNode(); }} className="inline-flex items-center gap-1">
              <input
                autoFocus
                value={newLabel}
                onChange={(e) => setNewLabel(e.target.value)}
                placeholder="Component name"
                className="h-7 w-32 rounded-md border border-border bg-background px-2 text-xs outline-none focus:border-primary"
              />
              <button type="submit" className="h-7 rounded-md bg-primary px-2 text-[11px] font-medium text-primary-foreground">Add</button>
            </form>
          ) : (
            <button type="button" onClick={() => setAdding(true)} className="inline-flex items-center gap-1 rounded-lg border border-border px-2.5 py-1 text-[11px] font-medium hover:border-primary/50">
              <Plus className="h-3 w-3" /> Add node
            </button>
          )
        )}
        <div className="ml-auto flex items-center gap-2">
          {changedIds.length > 0 && (
            <span className="text-[11px] text-muted-foreground">{changedIds.length} changed</span>
          )}
          <button
            type="button"
            disabled={changedIds.length === 0 || reanalyze.isPending}
            onClick={() => reanalyze.mutate()}
            className="btn-glow inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[11px] font-semibold text-white transition-opacity disabled:opacity-40"
          >
            {reanalyze.isPending ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
            Re-analyze changes
          </button>
        </div>
      </div>

      <div className={cn("relative", heightClass)}>
        {rawNodes.length === 0 ? (
          <div className="grid h-full place-items-center text-sm text-muted-foreground">Diagram will appear when analysis completes</div>
        ) : (
          <ReactFlow
            nodes={displayNodes}
            edges={displayEdges}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onNodeClick={(_, n) => select(selectedId === n.id ? null : n.id)}
            onPaneClick={() => select(null)}
            nodesDraggable
            nodesConnectable={editMode}
            deleteKeyCode={editMode ? ["Backspace", "Delete"] : null}
            fitView
            onInit={(inst) => { rfRef.current = inst; setTimeout(() => inst.fitView({ padding: 0.15, minZoom: 0.1 }), 60); }}
            fitViewOptions={{ padding: 0.15, minZoom: 0.1 }}
            minZoom={0.1}
            proOptions={{ hideAttribution: true }}
          >
            <Background gap={22} size={1} color="hsl(var(--border))" />
            <Controls className="!bg-card !border-border" showInteractive={false} />
            {showMiniMap && <MiniMap className="!bg-card !border-border !hidden sm:!block" maskColor="hsl(var(--background) / 0.7)" />}
          </ReactFlow>
        )}

        <div className="pointer-events-none absolute bottom-3 left-12 z-10 hidden max-w-[70%] flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-border bg-card/90 px-2.5 py-1.5 text-[10px] text-muted-foreground backdrop-blur sm:flex">
          {overlay === "severity" && (["critical", "high", "medium", "low"] as Severity[]).map((s) => (
            <span key={s} className="flex items-center gap-1 capitalize"><span className="h-2 w-2 rounded-full" style={{ background: SEV_COLOR[s] }} />{s}</span>
          ))}
          {overlay === "conversation" && <span>Brighter = more agent messages mention the component</span>}
          {overlay === "blast" && (selectedId ? (
            <>
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-red-500" />Selected</span>
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-orange-400" />Downstream</span>
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-sky-400" />Upstream</span>
            </>
          ) : <span>Select a node to see its blast radius</span>)}
        </div>

        {selectedId && (
          <NodeDrawer
            nodeId={selectedId}
            label={labelOf(selectedId)}
            findings={drawerFindings}
            messages={drawerMessages}
            upstream={blast.upstream.map((id) => ({ id, label: labelOf(id) }))}
            downstream={blast.downstream.map((id) => ({ id, label: labelOf(id) }))}
            editMode={editMode}
            onClose={() => select(null)}
            onDelete={() => deleteNode(selectedId)}
            onJump={(id) => select(id)}
            onSelectMessage={props.onSelectMessage}
          />
        )}
      </div>

      {result && <ReanalyzeDiff result={result} onClose={() => setResult(null)} />}
    </div>
  );
}

export default ArchMap;
