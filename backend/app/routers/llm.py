"""LLM keys (BYOK), preferences, usage ledger and route preview.

Security: the plaintext API key is accepted only on POST /keys, encrypted
immediately and never returned, logged or placed in an error body.
"""
import os
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.auth import get_current_user, log_audit_event
from app.config import get_settings
from app.database import get_db
from app.limiter import limiter
from app.models import Analysis, LlmUsage, Profile, UserLlmKey, UserLlmPreference
from app.routers.analyses import _user_can_access
from app.services import llm as llm_mod
from app.services import llm_router
from app.services.llm_context import current_context, request_scope_dependency, spent_this_month
from app.services.secret_store import EncryptionNotConfigured, decrypt_secret, encrypt_secret, redact
from app.services.url_guard import validate_base_url

router = APIRouter(prefix="/api/llm", tags=["llm"], dependencies=[Depends(request_scope_dependency())])
analysis_router = APIRouter(prefix="/api/analyses", tags=["llm"])

MAX_KEYS_PER_USER = 10
TIER_KEYS = ("light", "standard", "heavy")


def _write_limit() -> str:
    return os.environ.get("LLM_KEYS_RATE_LIMIT", "10/minute")


def _read_limit() -> str:
    return os.environ.get("LLM_READ_RATE_LIMIT", "120/minute")


# ── Schemas ──

class KeyCreate(BaseModel):
    provider: str
    label: str | None = Field(default=None, max_length=128)
    api_key: str = Field(min_length=8, max_length=512)
    base_url: str | None = Field(default=None, max_length=512)
    models: dict[str, str] | None = None

    @field_validator("api_key")
    @classmethod
    def _strip_key(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 8 or any(c.isspace() for c in v):
            raise ValueError("api_key is malformed")
        return v


class KeyOut(BaseModel):
    id: str
    provider: str
    label: str | None
    key_hint: str | None
    base_url: str | None
    models: dict[str, str] | None
    status: str
    last_used_at: datetime | None
    created_at: datetime


class PreferencesBody(BaseModel):
    cost_mode: Literal["auto", "cheapest", "quality"] = "auto"
    monthly_budget_usd: float | None = Field(default=None, ge=0, le=1_000_000)
    byok_only: bool = False


class RoutePreviewBody(BaseModel):
    task: str
    node_count: int = Field(default=0, ge=0, le=100_000)
    edge_count: int = Field(default=0, ge=0, le=100_000)
    prompt_chars: int | None = Field(default=None, ge=0, le=5_000_000)


def _out(k: UserLlmKey) -> KeyOut:
    return KeyOut(id=str(k.id), provider=k.provider, label=k.label, key_hint=k.key_hint,
                  base_url=k.base_url, models=k.models_json or None, status=k.status,
                  last_used_at=k.last_used_at, created_at=k.created_at)


def _get_key(db: Session, user: Profile, key_id: str) -> UserLlmKey:
    try:
        k = db.get(UserLlmKey, key_id)
    except Exception:
        k = None
    if k is None or str(k.user_id) != str(user.id):
        raise HTTPException(status_code=404, detail="Key not found")
    return k


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ── Providers ──

@router.get("/providers")
@limiter.limit(_read_limit)
def list_providers(request: Request, user: Annotated[Profile, Depends(get_current_user)]):
    return [{
        "provider": name,
        "label": llm_router.PROVIDER_LABELS.get(name, name),
        "supports_vision": bool(llm_router.VISION_MODELS.get(name)),
        "requires_base_url": name in llm_router.REQUIRES_BASE_URL,
        "default_models": dict(models),
    } for name, models in llm_router.PROVIDER_MODELS.items()]


# ── Keys ──

@router.get("/keys", response_model=list[KeyOut])
@limiter.limit(_read_limit)
def list_keys(request: Request, user: Annotated[Profile, Depends(get_current_user)],
              db: Annotated[Session, Depends(get_db)]):
    rows = db.query(UserLlmKey).filter(UserLlmKey.user_id == user.id) \
        .order_by(UserLlmKey.created_at).all()
    return [_out(k) for k in rows]


@router.post("/keys", response_model=KeyOut, status_code=201)
@limiter.limit(_write_limit)
def create_key(request: Request, body: KeyCreate, user: Annotated[Profile, Depends(get_current_user)],
               db: Annotated[Session, Depends(get_db)]):
    provider = body.provider.strip().lower()
    if provider not in llm_router.PROVIDER_MODELS:
        raise HTTPException(status_code=422, detail="Unsupported provider")

    models = None
    if body.models:
        bad = set(body.models) - set(TIER_KEYS)
        if bad:
            raise HTTPException(status_code=422, detail="models may only set light, standard, heavy")
        models = {k: v.strip() for k, v in body.models.items() if v and v.strip()}
        if any(len(v) > 128 or any(c.isspace() for c in v) for v in models.values()):
            raise HTTPException(status_code=422, detail="Invalid model id")
        models = models or None

    base_url = None
    if body.base_url:
        try:
            base_url = validate_base_url(provider, body.base_url, get_settings().dev_mode)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
    elif provider in llm_router.REQUIRES_BASE_URL:
        raise HTTPException(status_code=422, detail="base_url is required for this provider")

    # Refuse to store keys without a master key (outside dev_mode).
    try:
        encrypted = encrypt_secret(body.api_key)
    except EncryptionNotConfigured:
        raise HTTPException(status_code=503, detail="Key storage is not configured on this server")

    count = db.query(UserLlmKey).filter(UserLlmKey.user_id == user.id,
                                        UserLlmKey.status != "revoked").count()
    if count >= MAX_KEYS_PER_USER:
        raise HTTPException(status_code=409, detail=f"Key limit reached ({MAX_KEYS_PER_USER})")

    check = llm_mod.validate_key(provider, body.api_key, base_url, models)
    if check.get("status") == "rejected":
        raise HTTPException(status_code=422, detail="key rejected by provider")

    row = UserLlmKey(user_id=user.id, provider=provider, label=(body.label or "").strip() or None,
                     encrypted_key=encrypted, key_hint=body.api_key[-4:], base_url=base_url,
                     models_json=models, status="active")
    db.add(row)
    db.flush()
    log_audit_event(db, actor_id=str(user.id), action="llm_key.create", entity_type="llm_key",
                    entity_id=str(row.id), metadata={"provider": provider,
                                                      "validated": check.get("status") == "ok"},
                    ip_address=_ip(request))
    db.commit()
    db.refresh(row)
    return _out(row)


@router.post("/keys/{key_id}/test")
@limiter.limit(_write_limit)
def test_key(request: Request, key_id: str, user: Annotated[Profile, Depends(get_current_user)],
             db: Annotated[Session, Depends(get_db)]):
    k = _get_key(db, user, key_id)
    # Re-check a stored custom URL at use time: DNS/host rules may have changed
    # since the key was first saved.
    if k.base_url:
        try:
            base_url = validate_base_url(k.provider, k.base_url, get_settings().dev_mode)
        except ValueError as e:
            k.status = "invalid"
            db.commit()
            return {"ok": False, "latency_ms": 0, "error": str(e)}
    else:
        base_url = None
    secret = decrypt_secret(k.encrypted_key)
    if secret is None:
        result = {"status": "rejected", "latency_ms": 0, "error": "stored key could not be decrypted"}
    else:
        result = llm_mod.validate_key(k.provider, secret, base_url, k.models_json)
    ok = result.get("status") == "ok"
    if result.get("status") == "rejected" or secret is None:
        k.status = "invalid"
    elif ok and k.status == "invalid":
        k.status = "active"
    log_audit_event(db, actor_id=str(user.id), action="llm_key.test", entity_type="llm_key",
                    entity_id=str(k.id), metadata={"provider": k.provider, "ok": ok},
                    ip_address=_ip(request))
    db.commit()
    err = None if ok else redact(str(result.get("error") or "test failed"), [secret or ""])
    return {"ok": ok, "latency_ms": int(result.get("latency_ms") or 0), "error": err}


@router.delete("/keys/{key_id}", status_code=204)
@limiter.limit(_write_limit)
def delete_key(request: Request, key_id: str, user: Annotated[Profile, Depends(get_current_user)],
               db: Annotated[Session, Depends(get_db)]):
    k = _get_key(db, user, key_id)
    provider = k.provider
    db.delete(k)
    log_audit_event(db, actor_id=str(user.id), action="llm_key.delete", entity_type="llm_key",
                    entity_id=str(key_id), metadata={"provider": provider}, ip_address=_ip(request))
    db.commit()
    return Response(status_code=204)


# ── Preferences ──

def _pref_out(p: UserLlmPreference | None) -> dict:
    if p is None:
        return {"cost_mode": "auto", "monthly_budget_usd": None, "byok_only": False}
    return {"cost_mode": p.cost_mode or "auto", "monthly_budget_usd": p.monthly_budget_usd,
            "byok_only": bool(p.byok_only)}


@router.get("/preferences")
@limiter.limit(_read_limit)
def get_preferences(request: Request, user: Annotated[Profile, Depends(get_current_user)],
                    db: Annotated[Session, Depends(get_db)]):
    return _pref_out(db.get(UserLlmPreference, user.id))


@router.put("/preferences")
@limiter.limit(_write_limit)
def put_preferences(request: Request, body: PreferencesBody,
                    user: Annotated[Profile, Depends(get_current_user)],
                    db: Annotated[Session, Depends(get_db)]):
    p = db.get(UserLlmPreference, user.id)
    if p is None:
        p = UserLlmPreference(user_id=user.id)
        db.add(p)
    p.cost_mode, p.monthly_budget_usd, p.byok_only = body.cost_mode, body.monthly_budget_usd, body.byok_only
    db.commit()
    return _pref_out(p)


# ── Usage ──

@router.get("/usage")
@limiter.limit(_read_limit)
def usage(request: Request, user: Annotated[Profile, Depends(get_current_user)],
          db: Annotated[Session, Depends(get_db)], days: int = 30):
    days = max(1, min(int(days), 365))
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.query(LlmUsage).filter(LlmUsage.user_id == user.id, LlmUsage.created_at >= since,
                                     LlmUsage.ok.is_(True)).all()
    tiers: dict[str, dict] = {}
    provs: dict[str, dict] = {}
    day_map: dict[str, dict] = {}
    total = saved = 0.0
    byok_calls = 0
    for r in rows:
        total += r.est_cost_usd or 0.0
        saved += max(0.0, (r.heavy_cost_usd or 0.0) - (r.est_cost_usd or 0.0))
        byok_calls += 1 if r.byok else 0
        t = tiers.setdefault(r.tier, {"tier": r.tier, "calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0})
        t["calls"] += 1
        t["tokens_in"] += r.tokens_in or 0
        t["tokens_out"] += r.tokens_out or 0
        t["cost_usd"] += r.est_cost_usd or 0.0
        pv = provs.setdefault(r.provider, {"provider": r.provider, "calls": 0, "cost_usd": 0.0})
        pv["calls"] += 1
        pv["cost_usd"] += r.est_cost_usd or 0.0
        d = r.created_at.date().isoformat() if r.created_at else "unknown"
        dd = day_map.setdefault(d, {"date": d, "calls": 0, "cost_usd": 0.0})
        dd["calls"] += 1
        dd["cost_usd"] += r.est_cost_usd or 0.0
    pref = db.get(UserLlmPreference, user.id)
    budget = None
    if pref and pref.monthly_budget_usd is not None:
        budget = {"monthly_budget_usd": pref.monthly_budget_usd,
                  "spent_this_month_usd": round(spent_this_month(db, str(user.id)), 6)}
    rnd = lambda items: [{**i, "cost_usd": round(i["cost_usd"], 6)} for i in items]  # noqa: E731
    return {
        "total_cost_usd": round(total, 6),
        "total_calls": len(rows),
        "byok_calls": byok_calls,
        "platform_calls": len(rows) - byok_calls,
        "saved_vs_heavy_usd": round(saved, 6),
        "by_tier": rnd([tiers[t] for t in TIER_KEYS if t in tiers]),
        "by_provider": rnd(sorted(provs.values(), key=lambda x: -x["cost_usd"])),
        "by_day": rnd(sorted(day_map.values(), key=lambda x: x["date"])),
        "budget": budget,
    }


# ── Route preview ──

@router.post("/route-preview")
@limiter.limit(_read_limit)
def route_preview(request: Request, body: RoutePreviewBody,
                  user: Annotated[Profile, Depends(get_current_user)],
                  db: Annotated[Session, Depends(get_db)]):
    task = body.task.strip().lower()
    if task not in llm_router.TASK_WEIGHTS:
        raise HTTPException(status_code=422, detail="Unknown task")
    ctx = current_context()
    cands = llm_mod._candidates(ctx)
    d = llm_router.classify(
        task, body.node_count, body.edge_count,
        body.prompt_chars if body.prompt_chars is not None else 2000,
        ctx.cost_mode if ctx else "auto", ctx.budget if ctx else None, candidates=cands)
    return {"tier": d.tier, "provider": d.provider, "model": d.model,
            "est_cost_usd": round(d.est_cost_usd, 6), "reasons": d.reasons, "byok": d.byok}


# ── Per-analysis cost ──

@analysis_router.get("/{analysis_id}/llm-cost")
def analysis_llm_cost(analysis_id: str, user: Annotated[Profile, Depends(get_current_user)],
                      db: Annotated[Session, Depends(get_db)]):
    a = db.get(Analysis, analysis_id)
    if not a or a.deleted_at is not None or not _user_can_access(db, user.id, a):
        raise HTTPException(status_code=404, detail="Analysis not found")
    rows = db.query(LlmUsage).filter(LlmUsage.analysis_id == a.id, LlmUsage.ok.is_(True)).all()
    tiers: dict[str, dict] = {}
    tasks: dict[str, dict] = {}
    for r in rows:
        t = tiers.setdefault(r.tier, {"tier": r.tier, "calls": 0, "cost_usd": 0.0})
        t["calls"] += 1
        t["cost_usd"] += r.est_cost_usd or 0.0
        k = tasks.setdefault(r.task, {"task": r.task, "calls": 0, "cost_usd": 0.0})
        k["calls"] += 1
        k["cost_usd"] += r.est_cost_usd or 0.0
    rnd = lambda items: [{**i, "cost_usd": round(i["cost_usd"], 6)} for i in items]  # noqa: E731
    return {
        "total_cost_usd": round(sum(r.est_cost_usd or 0.0 for r in rows), 6),
        "calls": len(rows),
        "by_tier": rnd([tiers[t] for t in TIER_KEYS if t in tiers]),
        "by_task": rnd(sorted(tasks.values(), key=lambda x: -x["cost_usd"])),
    }
