import uuid as _uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, Uuid

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    return str(_uuid.uuid4())


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    plan: Mapped[str] = mapped_column(String(32), default="hobby")
    analyses_used: Mapped[int] = mapped_column(Integer, default=0)
    analyses_limit: Mapped[int] = mapped_column(Integer, default=10)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    memberships: Mapped[list["WorkspaceMember"]] = relationship(back_populates="user")
    analyses: Mapped[list["Analysis"]] = relationship(back_populates="author")


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    name: Mapped[str] = mapped_column(String(255))
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    plan: Mapped[str] = mapped_column(String(32), default="hobby")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    members: Mapped[list["WorkspaceMember"]] = relationship(back_populates="workspace")
    analyses: Mapped[list["Analysis"]] = relationship(back_populates="workspace")
    quota: Mapped["WorkspaceQuota"] = relationship(back_populates="workspace")


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user"),)

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(32), default="editor")

    workspace: Mapped["Workspace"] = relationship(back_populates="members")
    user: Mapped["Profile"] = relationship(back_populates="memberships")


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id"), index=True)
    author_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.id"), index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    name: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(32))
    diagram_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    scores: Mapped[dict] = mapped_column(JSON, default=dict)
    diagram_nodes: Mapped[list] = mapped_column(JSON, default=list)
    diagram_edges: Mapped[list] = mapped_column(JSON, default=list)
    # Phase 1: Generator / Redesign / Pair Architect support
    analysis_mode: Mapped[str] = mapped_column(String(32), default="review")
    generation_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_artifacts: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    mediator_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    failed_step: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    used_heuristic: Mapped[bool] = mapped_column(Boolean, default=False)
    score_source: Mapped[str | None] = mapped_column(String(32), nullable=True, default=None)

    workspace: Mapped["Workspace"] = relationship(back_populates="analyses")
    author: Mapped["Profile"] = relationship(back_populates="analyses")
    findings: Mapped[list["Finding"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")
    messages: Mapped[list["ChatMessage"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")
    a2a_sessions: Mapped[list["AgentSession"]] = relationship(cascade="all, delete-orphan")
    a2a_facts: Mapped[list["AgentFact"]] = relationship(cascade="all, delete-orphan")


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    analysis_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    agent: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(512))
    summary: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    node_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    modified_by: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), nullable=True, default=None)
    modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    confidence: Mapped[float | None] = mapped_column(nullable=True, default=None)

    analysis: Mapped["Analysis"] = relationship(back_populates="findings")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    analysis_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("analyses.id", ondelete="CASCADE"))
    user_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    analysis: Mapped["Analysis"] = relationship(back_populates="messages")


class FailedAnalysis(Base):
    __tablename__ = "failed_analyses"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    analysis_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("analyses.id"), index=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    failed_step: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    analysis: Mapped["Analysis"] = relationship()


class ShareLink(Base):
    __tablename__ = "share_links"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    analysis_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("analyses.id"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    scope: Mapped[str] = mapped_column(String(32), default="read")
    created_by: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    analysis: Mapped["Analysis"] = relationship()


class WorkspaceQuota(Base):
    __tablename__ = "workspace_quotas"

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    max_analyses: Mapped[int] = mapped_column(Integer, default=10)
    current_analyses: Mapped[int] = mapped_column(Integer, default=0)

    workspace: Mapped["Workspace"] = relationship(back_populates="quota")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    actor_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)



# -- Agent-to-agent (A2A) / agent-to-client (A2C) ----------------------------


class AgentSession(Base):
    """One bounded multi-agent conversation about an analysis."""

    __tablename__ = "agent_sessions"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    analysis_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running")
    rounds: Mapped[int] = mapped_column(Integer, default=3)
    topic: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    score_deltas: Mapped[dict] = mapped_column(JSON, default=dict)
    final_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    verdict: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Engine bookkeeping (cursor, tensions, per-agent findings, facts) so a paused run can resume.
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    messages: Mapped[list["AgentMessage"]] = relationship(cascade="all, delete-orphan", order_by="AgentMessage.seq")
    questions: Mapped[list["AgentQuestion"]] = relationship(cascade="all, delete-orphan", order_by="AgentQuestion.seq")


class AgentMessage(Base):
    __tablename__ = "agent_messages"
    __table_args__ = (UniqueConstraint("session_id", "seq", name="uq_agent_message_seq"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("agent_sessions.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    round: Mapped[int] = mapped_column(Integer, default=1)
    sender: Mapped[str] = mapped_column(String(32))
    recipient: Mapped[str] = mapped_column(String(32), default="all")
    type: Mapped[str] = mapped_column(String(32))
    content: Mapped[str] = mapped_column(Text)
    node_ids: Mapped[list] = mapped_column(JSON, default=list)
    score_delta: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentQuestion(Base):
    """A question an agent asked the user (A2C)."""

    __tablename__ = "agent_questions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("agent_sessions.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    key: Mapped[str] = mapped_column(String(128))
    agent: Mapped[str] = mapped_column(String(32))
    question: Mapped[str] = mapped_column(Text)
    node_ids: Mapped[list] = mapped_column(JSON, default=list)
    answered: Mapped[bool] = mapped_column(Boolean, default=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentFact(Base):
    """A user-provided answer kept on the analysis so later sessions do not re-ask."""

    __tablename__ = "agent_facts"
    __table_args__ = (UniqueConstraint("analysis_id", "key", name="uq_agent_fact_key"),)

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    analysis_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), nullable=True)
    key: Mapped[str] = mapped_column(String(128))
    agent: Mapped[str] = mapped_column(String(32))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    node_ids: Mapped[list] = mapped_column(JSON, default=list)
    sentiment: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# -- Bring-your-own LLM keys, preferences and usage ---------------------------


class UserLlmKey(Base):
    """A provider API key a user supplied; stored encrypted, never returned."""

    __tablename__ = "user_llm_keys"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    encrypted_key: Mapped[str] = mapped_column(Text)
    key_hint: Mapped[str | None] = mapped_column(String(8), nullable=True)
    base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    models_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active|invalid|revoked
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserLlmPreference(Base):
    __tablename__ = "user_llm_preferences"

    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    cost_mode: Mapped[str] = mapped_column(String(16), default="auto")  # auto|cheapest|quality
    monthly_budget_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    byok_only: Mapped[bool] = mapped_column(Boolean, default=False)


class LlmUsage(Base):
    """Ledger of real provider calls. Never holds prompts, responses or keys."""

    __tablename__ = "llm_usage"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_id)
    user_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=True)
    analysis_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(128))
    tier: Mapped[str] = mapped_column(String(16))
    task: Mapped[str] = mapped_column(String(48))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    est_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    heavy_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)  # same tokens on heavy tier
    byok: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_llm_usage_user_id_created_at", "user_id", "created_at"),)
