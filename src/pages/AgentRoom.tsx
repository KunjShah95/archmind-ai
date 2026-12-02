import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Loader2, MessagesSquare, Sparkles, Swords } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { AGENTS, overallScore } from "@/lib/types";
import type { A2AMessage, A2ASession } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ArchMap } from "@/components/map/ArchMap";
import { highlightedNodeIds } from "@/components/map/graph";
import { MessageBubble } from "@/components/a2a/MessageBubble";
import { QuestionCard } from "@/components/a2a/QuestionCard";
import { VerdictCard } from "@/components/a2a/VerdictCard";
import { ReplayBar } from "@/components/a2a/ReplayBar";
import { actor } from "@/components/a2a/meta-data";
import { AgentAvatar } from "@/components/a2a/meta";
import { LlmCostChip } from "@/components/llm/LlmCostChip";
import {
  deltaTone, findReplyTarget, formatDelta, formatTransition, runningDeltas, visibleMessages,
} from "@/components/a2a/logic";

const REPLAY_MS = 1100;

export default function AgentRoom() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [rounds, setRounds] = useState(3);
  const [topic, setTopic] = useState("");
  const [cursor, setCursor] = useState<number | null>(null); // null = live (all messages)
  const [playing, setPlaying] = useState(false);
  const [selectedSeq, setSelectedSeq] = useState<number | null>(null);
  const [hoverIds, setHoverIds] = useState<string[]>([]);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);

  const { data: analysis } = useQuery({
    queryKey: ["analysis", id],
    queryFn: () => api.getAnalysis(id!),
    enabled: Boolean(id),
  });

  const { data: session, isLoading } = useQuery({
    queryKey: ["a2a", id],
    queryFn: () => api.latestA2A(id!),
    enabled: Boolean(id),
    refetchInterval: (q) => (q.state.data?.status === "running" ? 2000 : false),
  });

  const setSession = useCallback((s: A2ASession) => qc.setQueryData(["a2a", id], s), [qc, id]);

  const run = useMutation({
    mutationFn: () => api.runA2A(id!, { rounds, ...(topic.trim() ? { topic: topic.trim() } : {}) }),
    onSuccess: (s) => { setSession(s); setCursor(null); setSelectedSeq(null); setPlaying(false); },
    onError: () => toast.error("Could not start the debate"),
  });

  const answer = useMutation({
    mutationFn: (v: { question_id: string; answer: string }) => api.answerA2A(id!, session!.id, v),
    onSuccess: (s) => { setSession(s); },
    onError: () => toast.error("Could not send your answer"),
  });

  const all = useMemo(() => [...(session?.messages ?? [])].sort((a, b) => a.seq - b.seq), [session]);
  const total = all.length;
  const effective = cursor ?? total;
  const shown = useMemo(() => visibleMessages(all, effective), [all, effective]);
  const atEnd = effective >= total;

  // Replay timer
  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => {
      setCursor((c) => {
        const next = (c ?? 0) + 1;
        if (next >= total) { setPlaying(false); return null; }
        return next;
      });
    }, REPLAY_MS);
    return () => clearInterval(t);
  }, [playing, total]);

  const togglePlay = () => {
    if (playing) { setPlaying(false); return; }
    if (cursor === null || cursor >= total) setCursor(0);
    setSelectedSeq(null);
    setPlaying(true);
  };
  const scrub = (n: number) => {
    setPlaying(false);
    setSelectedSeq(null);
    setCursor(n >= total ? null : n);
  };

  const nodes = useMemo(() => analysis?.diagram_nodes ?? [], [analysis]);
  const edges = useMemo(() => analysis?.diagram_edges ?? [], [analysis]);
  const labels = useMemo(() => new Map(nodes.map((n) => [n.id, n.data.label])), [nodes]);
  const nodeLabel = useCallback((nid: string) => labels.get(nid) ?? nid, [labels]);
  const validIds = useMemo(() => new Set(nodes.map((n) => n.id)), [nodes]);

  const focused: A2AMessage | undefined = useMemo(
    () => (selectedSeq !== null ? shown.find((m) => m.seq === selectedSeq) : shown[shown.length - 1]),
    [shown, selectedSeq],
  );
  const highlight = useMemo(
    () => [...new Set([...highlightedNodeIds(focused ? [focused] : [], validIds), ...hoverIds])],
    [focused, hoverIds, validIds],
  );

  const pendingQuestion = session?.status === "waiting_user" && atEnd ? session.questions.find((q) => !q.answered) : undefined;

  // Auto-scroll to newest when live
  const endRef = useRef<HTMLDivElement>(null);
  const prevLen = useRef(0);
  useEffect(() => {
    const grew = prevLen.current > 0 && shown.length !== prevLen.current;
    prevLen.current = shown.length;
    if (!grew && !pendingQuestion) return;
    if (prevLen.current === 0) return;
    if (cursor === null || playing) endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [shown.length, pendingQuestion, cursor, playing]);

  // Score chips
  const deltas = atEnd ? (session?.score_deltas ?? {}) : runningDeltas(shown);
  const base = session?.base_scores ?? analysis?.scores ?? {};
  const after = (k: string) => (atEnd ? session?.final_scores?.[k] : (base[k] ?? 0) + (deltas[k] ?? 0));
  const beforeOverall = overallScore(base as Record<string, number>);
  const afterOverall = overallScore(
    Object.fromEntries(AGENTS.map((a) => [a.key, after(a.key) ?? base[a.key] ?? 0])),
  );

  const rounded = useMemo(() => {
    const groups: Array<{ round: number; msgs: A2AMessage[] }> = [];
    for (const m of shown) {
      const g = groups[groups.length - 1];
      if (g && g.round === m.round) g.msgs.push(m);
      else groups.push({ round: m.round, msgs: [m] });
    }
    return groups;
  }, [shown]);

  const busy = run.isPending || session?.status === "running";

  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6 md:p-8">
      <Link to={`/analyses/${id}`} className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to analysis
      </Link>

      <div className="relative mb-6 overflow-hidden rounded-2xl border border-border bg-card p-5 sm:p-6">
        <div className="glow-spot pointer-events-none absolute -right-24 -top-32 h-72 w-72" />
        <div className="relative flex flex-wrap items-start justify-between gap-5">
          <div className="min-w-0">
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <span className="section-label">Agent Room</span>
              <LlmCostChip analysisId={id} />
            </div>
            <h1 className="font-display text-2xl font-semibold tracking-tight md:text-3xl">
              <span className="gradient-text">Agents debate</span> {analysis?.name ? `· ${analysis.name}` : "your architecture"}
            </h1>
            <p className="mt-1.5 max-w-xl text-sm text-muted-foreground">
              Seven specialists challenge each other, ask you for facts they cannot infer, and a mediator rules on the tensions.
            </p>
          </div>
          <div className="flex w-full flex-col gap-2.5 sm:w-auto sm:min-w-[340px]">
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted-foreground">Rounds</span>
              <div className="inline-flex rounded-lg border border-border bg-background/50 p-0.5" role="group" aria-label="Rounds">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    type="button"
                    aria-pressed={rounds === n}
                    onClick={() => setRounds(n)}
                    className={cn(
                      "h-7 w-8 rounded-md text-xs font-medium transition-colors",
                      rounds === n ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
                    )}
                  >
                    {n}
                  </button>
                ))}
              </div>
            </div>
            <input
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Optional topic, e.g. “Can we drop Kafka?”"
              aria-label="Debate topic"
              className="h-9 rounded-md border border-border bg-background/60 px-3 text-sm outline-none focus:border-primary"
            />
            <button
              type="button"
              onClick={() => run.mutate()}
              disabled={busy || !id}
              className="btn-glow inline-flex h-10 items-center justify-center gap-2 rounded-lg px-5 text-sm font-semibold text-white transition-transform hover:-translate-y-0.5 disabled:opacity-60"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Swords className="h-4 w-4" />}
              {busy ? "Agents are debating…" : session ? "Start new debate" : "Start debate"}
            </button>
          </div>
        </div>
      </div>

      {session && (
        <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8" data-testid="score-strip">
          <div className="moving-border col-span-2 sm:col-span-4 lg:col-span-1">
            <div className="moving-border-inner flex h-full flex-col items-center justify-center p-2.5 text-center">
              <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Overall</div>
              <div className="font-display text-lg font-semibold tabular-nums">{formatTransition(beforeOverall, afterOverall)}</div>
            </div>
          </div>
          {AGENTS.map((a) => {
            const d = deltas[a.key] ?? 0;
            const tone = deltaTone(d);
            return (
              <div key={a.key} className="hover-lift rounded-xl border border-border bg-card p-2.5">
                <div className="flex items-center gap-1.5">
                  <AgentAvatar k={a.key} size={22} />
                  <span className="truncate text-[11px] font-medium">{actor(a.key).label}</span>
                </div>
                <div className="mt-1.5 flex items-center justify-between">
                  <span className="text-sm font-semibold tabular-nums">{formatTransition(base[a.key], after(a.key))}</span>
                  <span
                    className={cn(
                      "rounded px-1.5 py-0.5 text-[10px] font-semibold tabular-nums",
                      tone === "up" && "bg-success/10 text-success",
                      tone === "down" && "bg-danger/10 text-danger",
                      tone === "flat" && "bg-muted text-muted-foreground",
                    )}
                  >
                    {formatDelta(d)}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {session && total > 0 && (
        <div className="sticky top-2 z-20 mb-4">
          <ReplayBar total={total} cursor={effective} playing={playing} onCursor={scrub} onToggle={togglePlay} />
        </div>
      )}

      <div className="grid grid-cols-12 gap-4">
        <div className="col-span-12 space-y-4 lg:col-span-7">
          {isLoading && (
            <div className="flex items-center gap-2 p-8 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Loading debate…</div>
          )}
          {!isLoading && !session && (
            <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-border p-12 text-center">
              <div className="grid h-12 w-12 place-items-center rounded-xl border border-border bg-muted/40"><MessagesSquare className="h-5 w-5 text-muted-foreground" /></div>
              <p className="max-w-sm text-sm text-muted-foreground">No debate yet. Pick the number of rounds and start one: you will watch the agents argue and can answer when they ask you something.</p>
            </div>
          )}

          {session && (
            <div className="space-y-4 rounded-2xl border border-border bg-card/50 p-4 sm:p-5" data-testid="transcript">
              {rounded.map((g) => (
                <div key={g.round} className="space-y-4">
                  <div className="flex items-center gap-3 text-[11px] uppercase tracking-wider text-muted-foreground">
                    <span className="h-px flex-1 bg-border" /> Round {g.round} <span className="h-px flex-1 bg-border" />
                  </div>
                  {g.msgs.map((m) => (
                    <MessageBubble
                      key={m.id}
                      msg={m}
                      replyTo={findReplyTarget(shown, m)}
                      active={focused?.seq === m.seq}
                      nodeLabel={nodeLabel}
                      onSelect={(mm) => { setPlaying(false); setSelectedSeq(mm.seq); }}
                      onNodeHover={setHoverIds}
                      onNodeClick={(nid) => setSelectedNode(nid)}
                    />
                  ))}
                </div>
              ))}
              {session.status === "running" && atEnd && (
                <div className="flex items-center gap-2 text-xs text-muted-foreground"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Agents are typing…</div>
              )}
              {pendingQuestion && (
                <QuestionCard
                  key={pendingQuestion.id}
                  question={pendingQuestion}
                  pending={answer.isPending}
                  nodeLabel={nodeLabel}
                  onAnswer={(a) => answer.mutate({ question_id: pendingQuestion.id, answer: a })}
                />
              )}
              <div ref={endRef} />
            </div>
          )}

          {session?.verdict && atEnd && session.status === "complete" && <VerdictCard verdict={session.verdict} />}
        </div>

        <div className="col-span-12 lg:col-span-5">
          <div className="lg:sticky lg:top-20">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-sm font-medium"><Sparkles className="h-3.5 w-3.5 text-primary" /> Live architecture map</div>
              <Link to={`/analyses/${id}`} className="inline-flex items-center gap-1 text-xs text-primary hover:underline">Full view <ArrowRight className="h-3 w-3" /></Link>
            </div>
            <ArchMap
              analysisId={id ?? ""}
              nodes={nodes}
              edges={edges}
              findings={analysis?.findings ?? []}
              messages={shown}
              highlightNodeIds={highlight}
              selectedNodeId={selectedNode}
              onSelectNode={setSelectedNode}
              onSelectMessage={(m) => { setPlaying(false); setSelectedSeq(m.seq); }}
              defaultOverlay="conversation"
              heightClass="h-[420px] lg:h-[560px]"
              showMiniMap={false}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
