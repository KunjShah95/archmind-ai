import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    """Base for response schemas read off ORM rows.

    Supabase uses native ``uuid`` columns, so the driver returns ``UUID``
    objects where these schemas declare ``str``. Coerce them before validation
    so the same schema serves both SQLite (str ids) and Supabase (uuid ids).
    """

    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def _stringify_uuid(cls, v: Any) -> Any:
        return str(v) if isinstance(v, uuid.UUID) else v


class ProfileOut(ORMModel):
    id: str
    email: str
    full_name: str | None
    plan: str
    analyses_used: int
    analyses_limit: int


class WorkspaceOut(ORMModel):
    id: str
    name: str
    slug: str
    plan: str
    member_count: int = 0
    analysis_count: int = 0


class WorkspaceMemberOut(ORMModel):
    id: str
    user_id: str
    email: str
    full_name: str | None
    role: str


class FindingOut(ORMModel):
    id: str
    agent: str
    severity: str
    title: str
    summary: str
    recommendation: str
    node_id: str | None = None


class AnalysisSummary(ORMModel):
    id: str
    name: str
    diagram_type: str | None
    status: str
    scores: dict[str, int]
    workspace: str
    workspace_id: str
    author: str
    author_id: str
    uploaded_at: datetime


class AnalysisDetail(AnalysisSummary):
    source_type: str
    diagram_nodes: list[dict[str, Any]]
    diagram_edges: list[dict[str, Any]]
    findings: list[FindingOut]
    analysis_mode: str = "review"
    generation_prompt: str | None = None
    generated_artifacts: dict[str, Any] | None = None
    mediator_report: dict[str, Any] | None = None


class CreateAnalysisBody(BaseModel):
    name: str = "Untitled architecture"
    workspace_id: str | None = None
    source_type: str = "paste"
    diagram_type: str | None = None
    source_content: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatMessageOut(ORMModel):
    id: str
    role: str
    content: str
    created_at: datetime


class DemoLoginRequest(BaseModel):
    email: str
    password: str
    full_name: str | None = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: ProfileOut


class DashboardStats(BaseModel):
    total_analyses: int
    avg_score: int
    critical_findings: int
    resolved_findings: int
    analyses_used: int
    analyses_limit: int
    plan: str


# ── Phase 1: Generator ──

class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=10, max_length=4000)
    target_users: str | None = None
    cloud_provider: str | None = None
    constraints: dict[str, Any] | None = None


class GeneratedArchitecture(BaseModel):
    diagram_mermaid: str
    tech_stack: dict[str, Any]
    database_choices: list[dict[str, Any]]
    api_design: dict[str, Any]
    queue_system: dict[str, Any]
    cdn_strategy: dict[str, Any]
    kubernetes_manifest: str
    terraform_starter: str


# ── Phase 1: Redesign ──

class RedesignRequest(BaseModel):
    strategy: str = Field(
        description="One of: cost_optimized, performance_optimized, high_availability, enterprise_scale, startup_mvp, multi_region"
    )


class RedesignResult(BaseModel):
    strategy: str
    original_nodes: list[dict[str, Any]]
    original_edges: list[dict[str, Any]]
    redesigned_nodes: list[dict[str, Any]]
    redesigned_edges: list[dict[str, Any]]
    changes: list[dict[str, str]]
    trade_offs: list[dict[str, str]]
    summary: str


# ── Phase 1: Learning Mode ──

class ComponentExplanation(BaseModel):
    component: str
    what_it_does: str
    why_used: str
    alternatives: list[dict[str, str]]
    best_practices: list[str]
    common_mistakes: list[str]


class ArchitectureWalkthrough(BaseModel):
    title: str
    summary: str
    components: list[ComponentExplanation]
    connections: list[dict[str, str]]


# ── Phase 2: Simulation & Debate ──

class ChaosRequest(BaseModel):
    failed_node_id: str


class DebateRequest(BaseModel):
    topic: str
    agents: list[str] | None = None


# ── Phase 4: Pair Architect ──

class PairArchitectRequest(BaseModel):
    current_mermaid: str | None = None
    history: list[dict[str, Any]] = []
    new_message: str


# ── Phase 3B: Collaboration ──

class InviteMemberRequest(BaseModel):
    email: str
    role: str = "editor"


class UpdateMemberRoleRequest(BaseModel):
    role: str


class AuditEventOut(BaseModel):
    id: str
    actor: str
    actor_email: str
    action: str
    entity_type: str
    entity_id: str
    metadata: dict[str, Any] | None = None
    created_at: datetime


class VersionOut(BaseModel):
    id: str
    version_no: int
    change_type: str
    summary: str
    author: str
    author_id: str
    created_at: datetime
    scores: dict[str, int]


class ShareLinkOut(BaseModel):
    token: str
    url: str
    scope: str = "read"


# ── Integrations: Slack & GitHub ──

class SlackTestRequest(BaseModel):
    webhook_url: str


class SlackNotifyRequest(BaseModel):
    webhook_url: str
    analysis_id: str


class GithubImportRequest(BaseModel):
    repo_url: str
    workspace_id: str | None = None





# ── A2A (agent-to-agent) / A2C (agent-to-client) / incremental re-analysis ──

class A2ARunRequest(BaseModel):
    rounds: int | None = Field(default=None, ge=1, le=5)
    topic: str | None = Field(default=None, max_length=500)


class A2AAnswerRequest(BaseModel):
    question_id: str = Field(min_length=1, max_length=64)
    answer: str = Field(min_length=1, max_length=2000)


class A2AMessageOut(BaseModel):
    id: str
    seq: int
    round: int
    sender: str
    recipient: str
    type: str
    content: str
    node_ids: list[str] = []
    score_delta: dict[str, int] | None = None
    created_at: datetime


class A2AQuestionOut(BaseModel):
    id: str
    agent: str
    question: str
    node_ids: list[str] = []
    answered: bool
    answer: str | None = None


class A2ATensionOut(BaseModel):
    between: list[str]
    topic: str
    resolution: str


class A2AVerdictOut(BaseModel):
    summary: str
    final_score: int
    agreements: list[str] = []
    tensions: list[A2ATensionOut] = []


class A2ASessionOut(BaseModel):
    id: str
    analysis_id: str
    status: str  # 'running' | 'waiting_user' | 'complete'
    rounds: int
    messages: list[A2AMessageOut]
    questions: list[A2AQuestionOut]
    verdict: A2AVerdictOut | None = None
    score_deltas: dict[str, int]
    base_scores: dict[str, int]
    final_scores: dict[str, int]
    created_at: datetime


class ReanalyzeRequest(BaseModel):
    nodes: list[dict[str, Any]] = Field(max_length=200)
    edges: list[dict[str, Any]] = Field(max_length=500)
    changed_node_ids: list[str] = Field(default_factory=list, max_length=200)


class ReanalyzeResponse(BaseModel):
    agents_rerun: list[str]
    previous_scores: dict[str, int]
    scores: dict[str, int]
    findings: list[FindingOut]
