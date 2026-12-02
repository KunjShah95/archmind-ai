// Shared types for ArchMind AI

export type Severity = "low" | "medium" | "high" | "critical";
export type AgentStatus = "pending" | "running" | "completed" | "failed";
export type AnalysisMode = "review" | "generate" | "pair" | "iac_review" | "api_review" | "db_review";

export type AgentKey =
  | "scalability"
  | "security"
  | "reliability"
  | "performance"
  | "cost"
  | "maintainability"
  | "observability";

export const AGENTS: Array<{
  key: AgentKey;
  name: string;
  description: string;
  accent: string;
  icon: string;
}> = [
  { key: "scalability", name: "Scalability Agent", description: "Evaluates horizontal scaling, bottlenecks, and capacity headroom.", accent: "from-sky-500 to-cyan-400", icon: "TrendingUp" },
  { key: "security", name: "Security Agent", description: "Audits authn/z, network exposure, secrets, and threat surface.", accent: "from-rose-500 to-orange-400", icon: "ShieldCheck" },
  { key: "reliability", name: "Reliability Agent", description: "Checks failure modes, redundancy, SLOs, and recovery strategy.", accent: "from-emerald-500 to-teal-400", icon: "HeartPulse" },
  { key: "performance", name: "Performance Agent", description: "Analyzes latency, caching, query patterns, and hot paths.", accent: "from-violet-500 to-indigo-400", icon: "Gauge" },
  { key: "cost", name: "Cost Agent", description: "Estimates infra spend, idle waste, and right-sizing opportunities.", accent: "from-amber-500 to-yellow-400", icon: "DollarSign" },
  { key: "maintainability", name: "Maintainability Agent", description: "Reviews modularity, coupling, ownership, and developer ergonomics.", accent: "from-fuchsia-500 to-pink-400", icon: "Wrench" },
  { key: "observability", name: "Observability Agent", description: "Inspects logs, metrics, traces, and alerting coverage.", accent: "from-blue-500 to-indigo-500", icon: "Activity" },
];

export const SEVERITY_META: Record<Severity, { label: string; color: string }> = {
  low: { label: "Low", color: "text-muted-foreground bg-muted" },
  medium: { label: "Medium", color: "text-warning bg-warning/10" },
  high: { label: "High", color: "text-orange-400 bg-orange-500/10" },
  critical: { label: "Critical", color: "text-danger bg-danger/10" },
};

export function scoreColor(score: number) {
  if (score >= 80) return "text-success";
  if (score >= 65) return "text-warning";
  return "text-danger";
}

export function overallScore(scores: Record<string, number>) {
  const vals = Object.values(scores).filter((v) => v > 0);
  if (!vals.length) return 0;
  return Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
}

// ── Phase 1: Generator ──

export type GeneratedArtifacts = {
  tech_stack: Record<string, string>;
  database_choices: Array<{ name: string; purpose: string; rationale: string }>;
  api_design: Record<string, unknown>;
  queue_system: Record<string, unknown>;
  cdn_strategy: Record<string, unknown>;
  kubernetes_manifest: string;
  terraform_starter: string;
};

// ── Phase 1: Redesign ──

export type RedesignStrategy = {
  key: string;
  name: string;
  description: string;
  icon: string;
  accent: string;
};

export type RedesignChange = {
  type: "added" | "removed" | "modified";
  component: string;
  description: string;
};

export type RedesignTradeOff = {
  aspect: string;
  impact: "positive" | "negative" | "neutral";
  description: string;
};

export type RedesignResult = {
  strategy: string;
  original_nodes: Array<{ id: string; position: { x: number; y: number }; data: { label: string } }>;
  original_edges: Array<{ id: string; source: string; target: string }>;
  redesigned_nodes: Array<{ id: string; position: { x: number; y: number }; data: { label: string } }>;
  redesigned_edges: Array<{ id: string; source: string; target: string }>;
  changes: RedesignChange[];
  trade_offs: RedesignTradeOff[];
  summary: string;
};

// ── Phase 1: Learning Mode ──

export type ComponentExplanation = {
  component: string;
  what_it_does: string;
  why_used: string;
  alternatives: Array<{ name: string; trade_off: string }>;
  best_practices: string[];
  common_mistakes: string[];
};

export type ArchitectureWalkthrough = {
  title: string;
  summary: string;
  components: ComponentExplanation[];
  connections: Array<{ source: string; target: string; explanation: string }>;
};

// ── Copilot suggested questions ──

export const COPILOT_SUGGESTIONS = [
  { label: "Where's my bottleneck?", icon: "Search" },
  { label: "What if Redis fails?", icon: "AlertTriangle" },
  { label: "Can I remove Kafka?", icon: "Trash2" },
  { label: "How much at 1M users?", icon: "DollarSign" },
  { label: "Why is latency high?", icon: "Clock" },
  { label: "How to split this monolith?", icon: "GitBranch" },
];

// ── Mediator Report (Debate) ──

export type ConsolidatedFinding = {
  finding: string;
  severity: Severity;
  agents_flagged: AgentKey[];
  agents_disagree: AgentKey[] | null;
  trade_off: string | null;
  recommendation: string;
  confidence: number;
};

export type TopTension = {
  between: [AgentKey, AgentKey];
  topic: string;
  resolution: string;
};

export type MediatorReport = {
  consolidated_findings: ConsolidatedFinding[];
  final_score: number;
  score_by_agent: Record<AgentKey, number>;
  top_tensions: TopTension[];
};

// ── Phase 2: Simulation & Debate ──

export type TrafficScaleResult = {
  throughput_rps: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  latency_p99_ms: number;
  infra_cost_monthly_usd: number;
  autoscaling_instances: number;
  bottlenecks: string[];
};

export type SimulationResult = {
  results: Record<string, TrafficScaleResult>;
  summary: string;
};

export type CascadingFailure = {
  node_id: string;
  reason: string;
};

export type ChaosResult = {
  failed_node_id: string;
  blast_radius_node_ids: string[];
  cascading_failures: CascadingFailure[];
  recovery_time_estimation: string;
  severity: "low" | "medium" | "high" | "critical";
  mitigation_strategies: string[];
  summary: string;
};

export type NodeImpact = {
  node_id: string;
  label: string;
  impact_score: number;
  degree_centrality: number;
  in_degree: number;
  out_degree: number;
  affected_count: number;
};

export type DebateTurn = {
  agent: string;
  argument: string;
};

export type TradeOffMatrix = {
  option: string;
  pros: string[];
  cons: string[];
};

export type DebateResult = {
  topic: string;
  debate_transcript: DebateTurn[];
  consensus_recommendation: string;
  trade_off_matrix: TradeOffMatrix[];
};

export type PatternEvaluation = {
  pattern_key: string;
  pattern_name: string;
  similarity_score_pct: number;
  matched_features: string[];
  missing_features: string[];
  analysis: string;
};

export type BenchmarkResult = {
  overall_similarity_pct: number;
  pattern_evaluations: PatternEvaluation[];
  key_recommendation: string;
};



// ── Agent-to-Agent (A2A) debate room & agent-to-client (A2C) questions ──

export type A2ASender = AgentKey | "mediator" | "user";
export type A2ARecipient = AgentKey | "all" | "user";
export type A2AMessageType =
  | "claim"
  | "challenge"
  | "support"
  | "request_evidence"
  | "revise_score"
  | "concede"
  | "question"
  | "answer"
  | "verdict";

export type A2AMessage = {
  id: string;
  seq: number;
  round: number;
  sender: A2ASender;
  recipient: A2ARecipient;
  type: A2AMessageType;
  content: string;
  node_ids: string[];
  score_delta: Record<string, number> | null;
  created_at: string;
};

export type A2AQuestion = {
  id: string;
  agent: AgentKey;
  question: string;
  node_ids: string[];
  answered: boolean;
  answer: string | null;
};

export type A2AVerdict = {
  summary: string;
  final_score: number;
  agreements: string[];
  tensions: Array<{ between: [string, string]; topic: string; resolution: string }>;
};

export type A2ASession = {
  id: string;
  analysis_id: string;
  status: "running" | "waiting_user" | "complete";
  rounds: number;
  messages: A2AMessage[];
  questions: A2AQuestion[];
  verdict: A2AVerdict | null;
  score_deltas: Record<string, number>;
  base_scores: Record<string, number>;
  final_scores: Record<string, number>;
  created_at: string;
};

export type ReanalyzeNode = { id: string; position: { x: number; y: number }; data: { label: string } };
export type ReanalyzeEdge = { id: string; source: string; target: string };

export type ReanalyzeResult = {
  agents_rerun: string[];
  previous_scores: Record<string, number>;
  scores: Record<string, number>;
  findings: Array<{
    id: string;
    agent: AgentKey;
    severity: Severity;
    title: string;
    summary: string;
    recommendation: string;
    node_id?: string | null;
  }>;
};

// ── LLM routing / BYOK ──
export type LlmTier = "light" | "standard" | "heavy";

export type LlmProvider = {
  provider: string;
  label: string;
  supports_vision: boolean;
  requires_base_url: boolean;
  default_models: Record<LlmTier, string>;
};

export type LlmKeyStatus = "active" | "invalid" | "revoked";

export type LlmKey = {
  id: string;
  provider: string;
  label: string | null;
  key_hint: string;
  base_url: string | null;
  models: Partial<Record<LlmTier, string>> | null;
  status: LlmKeyStatus;
  last_used_at: string | null;
  created_at: string;
};

export type LlmKeyCreate = {
  provider: string;
  label?: string;
  api_key: string;
  base_url?: string;
  models?: Partial<Record<LlmTier, string>>;
};

export type LlmKeyTestResult = { ok: boolean; latency_ms: number; error: string | null };

export type LlmCostMode = "auto" | "cheapest" | "quality";

export type LlmPreferences = {
  cost_mode: LlmCostMode;
  monthly_budget_usd: number | null;
  byok_only: boolean;
};

export type LlmUsage = {
  total_cost_usd: number;
  total_calls: number;
  byok_calls: number;
  platform_calls: number;
  saved_vs_heavy_usd: number;
  by_tier: Array<{ tier: LlmTier; calls: number; tokens_in: number; tokens_out: number; cost_usd: number }>;
  by_provider: Array<{ provider: string; calls: number; cost_usd: number }>;
  by_day: Array<{ date: string; calls: number; cost_usd: number }>;
  budget: { monthly_budget_usd: number; spent_this_month_usd: number } | null;
};

export type LlmRoutePreviewRequest = {
  task: string;
  node_count: number;
  edge_count: number;
  prompt_chars?: number;
};

export type LlmRoutePreview = {
  tier: LlmTier;
  provider: string | null;
  model: string | null;
  est_cost_usd: number;
  reasons: string[];
  byok: boolean;
};

export type AnalysisLlmCost = {
  total_cost_usd: number;
  calls: number;
  by_tier: Array<{ tier: LlmTier; calls: number; cost_usd: number }>;
  by_task: Array<{ task: string; calls: number; cost_usd: number }>;
};
