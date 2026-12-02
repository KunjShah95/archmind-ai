"""Request-scoped LLM context (contextvar) + usage ledger.

llm_scope(db, user, analysis_id, task) installs an LlmContext that llm_complete /
llm_vision_complete / llm_agent_analyze read, without threading parameters through
every call site. User keys and preferences load lazily on the first LLM call and
live only in this contextvar (decrypted, in memory, never logged or persisted).

Contextvars do NOT cross into FastAPI BackgroundTasks or new threads started by
us, so background entry points must enter llm_scope explicitly (see
analyses._run_pipeline_task).
"""

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterator

from app.services.llm_router import BudgetState
from app.services.secret_store import decrypt_secret

_logger = logging.getLogger(__name__)


@dataclass
class ByokProvider:
    name: str
    api_key: str = field(repr=False)
    key_id: str = ""
    base_url: str | None = None
    models: dict | None = None


@dataclass
class LlmContext:
    user_id: str | None
    db: object | None = None
    analysis_id: str | None = None
    task: str | None = None
    cost_mode: str = "auto"
    budget: BudgetState = field(default_factory=BudgetState)
    byok_only: bool = False
    byok_providers: list[ByokProvider] = field(default_factory=list)
    node_count: int = 0
    edge_count: int = 0
    loaded: bool = False
    pending_commit: bool = False
    # Keys proven invalid in this scope are skipped for the rest of the run.
    invalidated_keys: set[str] = field(default_factory=set)

    def ensure_loaded(self) -> "LlmContext":
        if self.loaded:
            return self
        self.loaded = True
        if self.db is None or not self.user_id:
            return self
        try:
            _load(self)
        except Exception as e:  # never let ledger/prefs problems break an analysis
            _logger.warning("llm_context_load_failed: %s", type(e).__name__)
        return self


_ctx: ContextVar[LlmContext | None] = ContextVar("llm_ctx", default=None)


def current_context() -> LlmContext | None:
    c = _ctx.get()
    return c.ensure_loaded() if c is not None else None


def month_start() -> datetime:
    n = datetime.now(timezone.utc)
    return n.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def spent_this_month(db, user_id: str) -> float:
    from sqlalchemy import func
    from app.models import LlmUsage
    v = db.query(func.coalesce(func.sum(LlmUsage.est_cost_usd), 0.0)).filter(
        LlmUsage.user_id == user_id, LlmUsage.byok.is_(False),
        LlmUsage.created_at >= month_start()).scalar()
    return float(v or 0.0)


def _load(ctx: LlmContext) -> None:
    from app.models import UserLlmKey, UserLlmPreference
    db, uid = ctx.db, ctx.user_id
    pref = db.get(UserLlmPreference, uid)
    if pref:
        ctx.cost_mode = pref.cost_mode or "auto"
        ctx.byok_only = bool(pref.byok_only)
        ctx.budget = BudgetState(pref.monthly_budget_usd, 0.0)
    if ctx.budget.monthly_budget_usd:
        ctx.budget.spent_usd = spent_this_month(db, uid)
    rows = db.query(UserLlmKey).filter(UserLlmKey.user_id == uid, UserLlmKey.status == "active") \
        .order_by(UserLlmKey.created_at).all()
    for r in rows:
        secret = decrypt_secret(r.encrypted_key)
        if secret is None:
            continue
        ctx.byok_providers.append(ByokProvider(
            name=r.provider, api_key=secret, key_id=r.id, base_url=r.base_url, models=r.models_json or None))


@contextmanager
def llm_scope(db, user, analysis_id: str | None = None, task: str | None = None,
              eager: bool = False) -> Iterator[LlmContext]:
    """Install an LlmContext for `user` (a Profile or a user-id string)."""
    uid = user if isinstance(user, str) or user is None else str(user.id)
    ctx = LlmContext(user_id=uid, db=db, analysis_id=analysis_id, task=task)
    token = _ctx.set(ctx)
    ok = False
    try:
        if eager:
            ctx.ensure_loaded()
        yield ctx
        ok = True
    finally:
        _ctx.reset(token)
        ctx.byok_providers = []  # drop decrypted keys as soon as the scope ends
        if ok and ctx.pending_commit and db is not None:
            try:
                db.commit()
            except Exception as e:
                # Never roll back the caller's session here: it may hold uncommitted
                # analysis work. Leave the session for the caller to handle.
                _logger.warning("llm_context_commit_failed: %s", type(e).__name__)


def set_graph_size(nodes: int, edges: int) -> None:
    c = _ctx.get()
    if c is not None:
        c.node_count, c.edge_count = nodes, edges


# ── Ledger ──────────────────────────────────────────────────────────────────

def record_usage(ctx: LlmContext | None, *, provider: str, model: str, tier: str, task: str,
                 tokens_in: int, tokens_out: int, cost: float, heavy_cost: float, byok: bool,
                 latency_ms: int, ok: bool, key_id: str | None = None, invalid_key: bool = False) -> None:
    """Persist one provider call. Stores no prompt, response or key material."""
    if ctx is None or ctx.db is None or not ctx.user_id:
        return
    from app.models import LlmUsage, UserLlmKey, utcnow
    db = ctx.db
    try:
        # SAVEPOINT: a ledger failure must not roll back the caller's pending work
        # (e.g. a flushed-but-uncommitted A2A session row).
        with db.begin_nested():
            db.add(LlmUsage(
                user_id=ctx.user_id, analysis_id=ctx.analysis_id, provider=provider, model=model[:128],
                tier=tier, task=task[:48], tokens_in=int(tokens_in), tokens_out=int(tokens_out),
                est_cost_usd=float(cost), heavy_cost_usd=float(heavy_cost), byok=byok,
                latency_ms=int(latency_ms), ok=ok))
            if byok and key_id:
                row = db.get(UserLlmKey, key_id)
                if row is not None:
                    if ok:
                        row.last_used_at = utcnow()
                    elif invalid_key:
                        row.status = "invalid"
            db.flush()
        ctx.pending_commit = True
        # BYOK spend is the user's money; it must never consume the platform budget.
        if ctx.budget.monthly_budget_usd and not byok:
            ctx.budget.spent_usd += float(cost)
        if invalid_key and key_id:
            ctx.invalidated_keys.add(key_id)
    except Exception as e:
        _logger.warning("llm_usage_record_failed: %s", type(e).__name__)


# ── FastAPI dependency (router-level) ───────────────────────────────────────

def _request_scope_dep():
    from typing import Annotated
    from fastapi import Cookie, Depends, HTTPException, Request
    from sqlalchemy.orm import Session
    from app.auth import get_current_user, security
    from app.database import get_db

    async def llm_request_scope(
        request: Request,
        creds=Depends(security),
        archmind_token: Annotated[str | None, Cookie()] = None,
        db: Session = Depends(get_db),
    ):
        user = None
        try:
            user = get_current_user(request, creds, archmind_token, db)
        except HTTPException:
            pass
        if user is None:
            yield None
            return
        with llm_scope(db, user, analysis_id=request.path_params.get("analysis_id")) as ctx:
            yield ctx

    return llm_request_scope


def request_scope_dependency():
    return _request_scope_dep()
