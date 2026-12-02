"""BYOK endpoints, routing/fallback, ledger, security, background propagation."""
import json
import logging
import uuid

import pytest
from cryptography.fernet import Fernet

from app.config import get_settings
from app.limiter import limiter
from app.models import Analysis, AuditLog, LlmUsage, Profile, UserLlmKey, UserLlmPreference
from app.services import llm
from app.services.llm_context import llm_scope, spent_this_month

SECRET = "sk-test-SUPERSECRETVALUE1234567890"
SECRET2 = "sk-ant-SECONDSECRETVALUE0987654321"


def H(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", Fernet.generate_key().decode())
    monkeypatch.setattr(limiter, "enabled", False)
    monkeypatch.setattr(get_settings(), "dev_mode", False)


@pytest.fixture
def user(auth_user):
    return auth_user[0], H(auth_user[1])


@pytest.fixture
def other(db):
    from app.auth import create_access_token
    p = Profile(id=str(uuid.uuid4()), email="other2@example.com", full_name="O")
    db.add(p)
    db.commit()
    return p, H(create_access_token(p.id, p.email))


def add_key(client, hdr, provider="openai", key=SECRET, **kw):
    return client.post("/api/llm/keys", json={"provider": provider, "api_key": key, **kw}, headers=hdr)


class Fake:
    """Replaces a provider caller; records calls and reports token usage."""

    def __init__(self, reply="OK", tin=1000, tout=500, fail=False):
        self.calls, self.reply, self.tin, self.tout, self.fail = [], reply, tin, tout, fail

    def __call__(self, p, prompt, system, *rest):
        self.calls.append({"model": p.model, "key": p.api_key, "byok": p.byok})
        if self.fail:
            llm._note(status=500, error="boom")
            return None
        llm._note(tokens_in=self.tin, tokens_out=self.tout)
        return self.reply


# ── endpoints ──

def test_providers(client, user):
    r = client.get("/api/llm/providers", headers=user[1])
    assert r.status_code == 200
    by = {p["provider"]: p for p in r.json()}
    assert by["anthropic"]["default_models"]["heavy"] and by["ollama"]["requires_base_url"]
    assert by["huggingface"]["supports_vision"] is False and by["openai"]["supports_vision"] is True


def test_auth_required(client):
    for m, u in [("get", "/api/llm/keys"), ("get", "/api/llm/usage"), ("get", "/api/llm/preferences"),
                 ("get", "/api/llm/providers"), ("post", "/api/llm/keys")]:
        assert getattr(client, m)(u).status_code == 401


def test_create_list_never_returns_secret(client, db, user, caplog):
    with caplog.at_level(logging.DEBUG):
        r = add_key(client, user[1], label="mine")
        assert r.status_code == 201
        body = r.json()
        assert body["key_hint"] == "7890" and body["status"] == "active" and body["models"] is None
        assert set(body) == {"id", "provider", "label", "key_hint", "base_url", "models",
                             "status", "last_used_at", "created_at"}
        lst = client.get("/api/llm/keys", headers=user[1])
        assert SECRET not in r.text and SECRET not in lst.text and "encrypted" not in lst.text
    row = db.query(UserLlmKey).one()
    assert SECRET not in row.encrypted_key and row.encrypted_key
    dump = json.dumps([[str(v) for v in vars(x).values()] for x in db.query(UserLlmKey).all()], default=str)
    assert SECRET not in dump
    assert SECRET not in caplog.text
    ev = db.query(AuditLog).filter_by(action="llm_key.create").one()
    assert SECRET not in json.dumps(ev.event_metadata) and ev.entity_id == row.id


def test_validation_errors(client, user):
    assert add_key(client, user[1], provider="evilcorp").status_code == 422
    assert add_key(client, user[1], key="short").status_code == 422
    assert add_key(client, user[1], models={"giant": "x"}).status_code == 422
    assert add_key(client, user[1], provider="ollama").status_code == 422  # base_url required


def test_models_override_roundtrip(client, user):
    r = add_key(client, user[1], models={"light": "gpt-4.1-nano"})
    assert r.json()["models"] == {"light": "gpt-4.1-nano"}


def test_rejected_key_not_stored(client, db, user, monkeypatch):
    monkeypatch.setattr(llm, "validate_key", lambda *a, **k: {"status": "rejected", "latency_ms": 3, "error": "x"})
    r = add_key(client, user[1])
    assert r.status_code == 422 and "rejected" in r.json()["detail"]
    assert SECRET not in r.text
    assert db.query(UserLlmKey).count() == 0


def test_unreachable_provider_still_stores(client, db, user, monkeypatch):
    monkeypatch.setattr(llm, "validate_key", lambda *a, **k: {"status": "unreachable", "latency_ms": 0, "error": "net"})
    assert add_key(client, user[1]).status_code == 201


def test_503_without_master_key_non_dev(client, user, monkeypatch):
    monkeypatch.delenv("LLM_KEY_ENCRYPTION_KEYS")
    r = add_key(client, user[1])
    assert r.status_code == 503 and SECRET not in r.text


def test_key_cap(client, user):
    for i in range(10):
        assert add_key(client, user[1], key=f"sk-test-key-number-{i:04d}").status_code == 201
    assert add_key(client, user[1]).status_code == 409


def test_ownership_404(client, db, user, other):
    kid = add_key(client, user[1]).json()["id"]
    assert client.get("/api/llm/keys", headers=other[1]).json() == []
    assert client.post(f"/api/llm/keys/{kid}/test", headers=other[1]).status_code == 404
    assert client.delete(f"/api/llm/keys/{kid}", headers=other[1]).status_code == 404
    assert client.delete(f"/api/llm/keys/{uuid.uuid4()}", headers=user[1]).status_code == 404
    assert client.delete("/api/llm/keys/not-a-uuid", headers=user[1]).status_code == 404
    assert db.query(UserLlmKey).count() == 1


def test_test_and_delete_audited(client, db, user, monkeypatch):
    kid = add_key(client, user[1]).json()["id"]
    r = client.post(f"/api/llm/keys/{kid}/test", headers=user[1])
    assert r.json() == {"ok": True, "latency_ms": 1, "error": None}
    monkeypatch.setattr(llm, "validate_key", lambda *a, **k: {"status": "rejected", "latency_ms": 2, "error": "key rejected by provider"})
    r = client.post(f"/api/llm/keys/{kid}/test", headers=user[1])
    assert r.json()["ok"] is False and r.json()["error"]
    assert client.get("/api/llm/keys", headers=user[1]).json()[0]["status"] == "invalid"
    assert client.delete(f"/api/llm/keys/{kid}", headers=user[1]).status_code == 204
    actions = [a.action for a in db.query(AuditLog).order_by(AuditLog.created_at)]
    assert actions.count("llm_key.test") == 2 and "llm_key.delete" in actions and "llm_key.create" in actions
    assert db.query(UserLlmKey).count() == 0


def test_test_error_never_leaks_key(client, user, monkeypatch):
    kid = add_key(client, user[1]).json()["id"]
    monkeypatch.setattr(llm, "validate_key", lambda p, key, *a, **k: {
        "status": "unreachable", "latency_ms": 0, "error": f"HTTP 500 for key {key}"})
    r = client.post(f"/api/llm/keys/{kid}/test", headers=user[1])
    assert SECRET not in r.text and r.json()["ok"] is False


@pytest.mark.parametrize("url", [
    "http://api.example.com/v1", "https://localhost/v1", "https://127.0.0.1/v1", "https://10.0.0.5/v1",
    "https://169.254.169.254/latest", "https://192.168.1.1/v1", "https://[::1]/v1",
    "https://user:pw@example.com/v1", "ftp://example.com", "not a url",
])
def test_ssrf_urls_rejected(client, user, url):
    r = add_key(client, user[1], provider="openai-compatible", base_url=url)
    assert r.status_code == 422, url


def test_ssrf_dns_resolving_to_private_rejected(client, user, monkeypatch):
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 443))])
    assert add_key(client, user[1], provider="openai-compatible", base_url="https://evil.example.com/v1").status_code == 422
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    r = add_key(client, user[1], provider="openai-compatible", base_url="https://good.example.com/v1/")
    assert r.status_code == 201 and r.json()["base_url"] == "https://good.example.com/v1"


def test_dev_mode_allows_local_http(client, user, monkeypatch):
    monkeypatch.setattr(get_settings(), "dev_mode", True)
    assert add_key(client, user[1], provider="ollama", base_url="http://localhost:11434").status_code == 201


def test_ollama_private_rejected_outside_dev(client, user):
    # Private endpoints must be operator-controlled (OLLAMA_BASE_URL or dev_mode),
    # never selectable through a user-supplied BYOK base_url.
    assert add_key(client, user[1], provider="ollama", base_url="https://10.0.0.5:11434").status_code == 422
    assert add_key(client, user[1], provider="ollama", base_url="https://169.254.169.254").status_code == 422


def test_rate_limit_sanity(client, user, monkeypatch):
    monkeypatch.setattr(limiter, "enabled", True)
    limiter.reset()
    monkeypatch.setenv("LLM_KEYS_RATE_LIMIT", "2/minute")
    codes = [add_key(client, user[1], key=f"sk-test-ratelimit-{i:03d}").status_code for i in range(4)]
    limiter.reset()
    assert codes[:2] == [201, 201] and codes[-1] == 429


def test_preferences(client, user):
    assert client.get("/api/llm/preferences", headers=user[1]).json() == {
        "cost_mode": "auto", "monthly_budget_usd": None, "byok_only": False}
    body = {"cost_mode": "cheapest", "monthly_budget_usd": 12.5, "byok_only": True}
    assert client.put("/api/llm/preferences", json=body, headers=user[1]).json() == body
    assert client.get("/api/llm/preferences", headers=user[1]).json() == body
    assert client.put("/api/llm/preferences", json={**body, "cost_mode": "turbo"}, headers=user[1]).status_code == 422
    assert client.put("/api/llm/preferences", json={**body, "monthly_budget_usd": -1}, headers=user[1]).status_code == 422


def test_route_preview(client, user, monkeypatch):
    r = client.post("/api/llm/route-preview", json={"task": "mediator", "node_count": 5, "edge_count": 4}, headers=user[1])
    assert r.status_code == 200
    assert r.json()["tier"] == "heavy" and r.json()["provider"] is None and r.json()["byok"] is False
    add_key(client, user[1], provider="anthropic", key=SECRET2)
    r = client.post("/api/llm/route-preview", json={"task": "chat", "node_count": 2, "edge_count": 1}, headers=user[1]).json()
    assert r["tier"] == "light" and r["provider"] == "anthropic" and r["model"] == "claude-haiku-4-5" and r["byok"]
    assert r["est_cost_usd"] > 0 and r["reasons"]
    assert client.post("/api/llm/route-preview", json={"task": "nope"}, headers=user[1]).status_code == 422


# ── routing, fallback, ledger ──

def run(db, profile, **kw):
    with llm_scope(db, profile, **kw.pop("scope", {})):
        return llm.llm_complete("sys", "hello world", **kw)


def test_byok_tried_first_then_platform_fallback(client, db, user, monkeypatch):
    add_key(client, user[1], provider="openai")
    monkeypatch.setenv("GROQ_API_KEY", "platform-groq-key")
    own, plat = Fake(fail=True), Fake("PLATFORM")
    monkeypatch.setitem(llm.DISPATCH, "openai", own)
    monkeypatch.setitem(llm.DISPATCH, "groq", plat)
    assert run(db, user[0], task="chat") == "PLATFORM"
    assert own.calls[0]["key"] == SECRET and own.calls[0]["byok"] and own.calls[0]["model"] == "gpt-4o-mini"
    assert plat.calls[0]["key"] == "platform-groq-key" and plat.calls[0]["model"] == "llama-3.1-8b-instant"
    rows = db.query(LlmUsage).order_by(LlmUsage.created_at).all()
    assert [(x.provider, x.byok, x.ok) for x in rows] == [("openai", True, False), ("groq", False, True)]
    # a failed call never marks the key invalid unless provider said 401/403
    assert db.query(UserLlmKey).one().status == "active"


def test_byok_success_skips_platform(client, db, user, monkeypatch):
    add_key(client, user[1], provider="openai")
    monkeypatch.setenv("GROQ_API_KEY", "platform-groq-key")
    own, plat = Fake("OWN"), Fake("PLATFORM")
    monkeypatch.setitem(llm.DISPATCH, "openai", own)
    monkeypatch.setitem(llm.DISPATCH, "groq", plat)
    assert run(db, user[0], task="mediator") == "OWN"
    assert not plat.calls and own.calls[0]["model"] == "gpt-4o"
    assert db.query(UserLlmKey).one().last_used_at is not None


def test_byok_only_has_no_platform_fallback(client, db, user, monkeypatch):
    add_key(client, user[1], provider="openai")
    client.put("/api/llm/preferences", json={"cost_mode": "auto", "monthly_budget_usd": None, "byok_only": True}, headers=user[1])
    monkeypatch.setenv("GROQ_API_KEY", "platform-groq-key")
    own, plat = Fake(fail=True), Fake("PLATFORM")
    monkeypatch.setitem(llm.DISPATCH, "openai", own)
    monkeypatch.setitem(llm.DISPATCH, "groq", plat)
    assert run(db, user[0], task="chat") is None
    assert not plat.calls and own.calls


def test_byok_only_without_keys_returns_none(db, user, monkeypatch):
    db.add(UserLlmPreference(user_id=user[0].id, byok_only=True))
    db.commit()
    monkeypatch.setenv("GROQ_API_KEY", "platform-groq-key")
    plat = Fake()
    monkeypatch.setitem(llm.DISPATCH, "groq", plat)
    assert run(db, user[0]) is None and not plat.calls


def test_no_scope_uses_platform_without_ledger(db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "platform-groq-key")
    monkeypatch.setitem(llm.DISPATCH, "groq", Fake("hi"))
    assert llm.llm_complete("s", "p", task="chat") == "hi"
    assert db.query(LlmUsage).count() == 0


def test_key_model_override_and_cost_mode(client, db, user, monkeypatch):
    add_key(client, user[1], provider="openai", models={"heavy": "gpt-custom"})
    own = Fake()
    monkeypatch.setitem(llm.DISPATCH, "openai", own)
    run(db, user[0], task="mediator")
    assert own.calls[-1]["model"] == "gpt-custom"
    client.put("/api/llm/preferences", json={"cost_mode": "cheapest", "monthly_budget_usd": None, "byok_only": False}, headers=user[1])
    run(db, user[0], task="mediator")
    assert own.calls[-1]["model"] == "gpt-4o-mini"      # capped to standard
    client.put("/api/llm/preferences", json={"cost_mode": "quality", "monthly_budget_usd": None, "byok_only": False}, headers=user[1])
    run(db, user[0], task="chat")
    assert own.calls[-1]["model"] == "gpt-custom"       # always heavy


def test_ledger_values_and_usage_endpoint(client, db, user, monkeypatch):
    add_key(client, user[1], provider="openai")
    monkeypatch.setitem(llm.DISPATCH, "openai", Fake(tin=1000, tout=500))
    run(db, user[0], task="chat")            # light gpt-4o-mini
    run(db, user[0], task="mediator")        # heavy gpt-4o
    rows = {x.tier: x for x in db.query(LlmUsage).all()}
    light, heavy = rows["light"], rows["heavy"]
    assert light.model == "gpt-4o-mini" and light.task == "chat" and light.byok and light.ok
    assert light.tokens_in == 1000 and light.tokens_out == 500
    assert light.est_cost_usd == pytest.approx((1000 * 0.15 + 500 * 0.60) / 1e6)
    assert light.heavy_cost_usd == pytest.approx((1000 * 2.5 + 500 * 10) / 1e6)
    assert heavy.est_cost_usd == pytest.approx(heavy.heavy_cost_usd)
    u = client.get("/api/llm/usage?days=7", headers=user[1]).json()
    assert u["total_calls"] == 2 and u["byok_calls"] == 2 and u["platform_calls"] == 0
    assert u["total_cost_usd"] == pytest.approx(light.est_cost_usd + heavy.est_cost_usd, abs=1e-6)
    assert u["saved_vs_heavy_usd"] == pytest.approx(light.heavy_cost_usd - light.est_cost_usd, abs=1e-6)
    assert [t["tier"] for t in u["by_tier"]] == ["light", "heavy"]
    assert u["by_provider"][0]["provider"] == "openai" and len(u["by_day"]) == 1 and u["budget"] is None
    client.put("/api/llm/preferences", json={"cost_mode": "auto", "monthly_budget_usd": 5, "byok_only": False}, headers=user[1])
    assert client.get("/api/llm/usage", headers=user[1]).json()["budget"]["monthly_budget_usd"] == 5


def test_token_estimate_when_provider_gives_none(client, db, user, monkeypatch):
    add_key(client, user[1], provider="openai")
    monkeypatch.setitem(llm.DISPATCH, "openai", lambda p, prompt, system: "x" * 400)
    run(db, user[0], task="chat")
    row = db.query(LlmUsage).one()
    assert row.tokens_in == len("sys" + "hello world") // 4 and row.tokens_out == 100


def test_ledger_has_no_prompt_or_key(client, db, user, monkeypatch):
    add_key(client, user[1], provider="openai")
    monkeypatch.setitem(llm.DISPATCH, "openai", Fake("RESPONSE-BODY-TEXT"))
    run(db, user[0], task="chat")
    dump = json.dumps([[str(v) for v in vars(x).values()] for x in db.query(LlmUsage).all()])
    for s in (SECRET, "hello world", "RESPONSE-BODY-TEXT"):
        assert s not in dump


def test_budget_downshift_platform_only(client, db, user, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "platform-gem")
    plat = Fake()
    monkeypatch.setitem(llm.DISPATCH, "gemini", plat)
    db.add(UserLlmPreference(user_id=user[0].id, monthly_budget_usd=1.0))
    db.add(LlmUsage(user_id=user[0].id, provider="x", model="m", tier="heavy", task="t",
                    est_cost_usd=0.85, ok=True))
    db.commit()
    run(db, user[0], task="mediator")
    assert plat.calls[-1]["model"] == "gemini-2.5-flash"          # 85% -> heavy downshifted to standard
    db.add(LlmUsage(user_id=user[0].id, provider="x", model="m", tier="heavy", task="t", est_cost_usd=0.2, ok=True))
    db.commit()
    run(db, user[0], task="mediator")
    assert plat.calls[-1]["model"] == "gemini-2.5-flash-lite"     # >=100% -> light
    # BYOK for the same user is never restricted
    add_key(client, user[1], provider="gemini", key="AIzaSyBYOKKEYVALUE1234567890abcdef")
    own = Fake()
    monkeypatch.setitem(llm.DISPATCH, "gemini", own)
    run(db, user[0], task="mediator")
    assert own.calls[-1]["model"] == "gemini-2.5-pro"


def test_byok_spend_does_not_consume_platform_budget(db, user):
    db.add(LlmUsage(user_id=user[0].id, provider="openai", model="m", tier="light", task="t",
                    est_cost_usd=2.0, byok=True, ok=True))
    db.add(LlmUsage(user_id=user[0].id, provider="groq", model="m", tier="heavy", task="t",
                    est_cost_usd=0.5, byok=False, ok=True))
    db.commit()
    assert spent_this_month(db, str(user[0].id)) == pytest.approx(0.5)


def test_401_marks_key_invalid(client, db, user, monkeypatch):
    add_key(client, user[1], provider="openai")

    def bad(p, prompt, system):
        llm._note(status=401, error="unauthorized")
        return None
    monkeypatch.setitem(llm.DISPATCH, "openai", bad)
    assert run(db, user[0], task="chat") is None
    assert client.get("/api/llm/keys", headers=user[1]).json()[0]["status"] == "invalid"
    assert run(db, user[0], task="chat") is None          # invalid keys are not tried again
    assert db.query(LlmUsage).count() == 1


def test_vision_prefers_vision_capable(client, db, user, monkeypatch):
    add_key(client, user[1], provider="huggingface", key="hf_abcdefghijklmnopqrstuvwx")
    add_key(client, user[1], provider="openai")
    own = Fake("VIS")
    monkeypatch.setitem(llm.VISION_DISPATCH, "openai", own)
    with llm_scope(db, user[0]):
        assert llm.llm_vision_complete("s", "p", b"img") == "VIS"
    assert own.calls[0]["model"] == "gpt-4o-mini"
    row = db.query(LlmUsage).one()
    assert row.task == "vision_extraction" and row.tier == "heavy" and row.provider == "openai"


def test_cache_key_includes_tier_model():
    a = llm._cache_key("openai", "light:gpt-4o-mini", "s", "p")
    assert a != llm._cache_key("openai", "heavy:gpt-4o", "s", "p")
    assert a != llm._cache_key("openai", "light:gpt-4o-mini", "s", "p", "user:1")


def test_provider_error_text_is_sanitized(db, monkeypatch, caplog):
    monkeypatch.setenv("GROQ_API_KEY", "platform-groq-KEYVALUE123456")

    def boom(*a, **k):
        raise OSError("connect failed for https://x/?key=platform-groq-KEYVALUE123456 Bearer platform-groq-KEYVALUE123456")
    monkeypatch.setattr(llm, "_urlopen", boom)
    with caplog.at_level(logging.DEBUG):
        assert llm.llm_complete("s", "p", task="chat") is None
    assert "platform-groq-KEYVALUE123456" not in caplog.text + "".join(str(r.__dict__) for r in caplog.records)


def test_native_anthropic_and_openai_requests(monkeypatch):
    import io
    seen = {}

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout=0):
        seen["url"], seen["h"], seen["body"] = req.full_url, {k.lower(): v for k, v in req.header_items()}, json.loads(req.data)
        if "anthropic" in req.full_url:
            return Resp(json.dumps({"content": [{"type": "text", "text": "A"}], "usage": {"input_tokens": 7, "output_tokens": 3}}).encode())
        return Resp(json.dumps({"choices": [{"message": {"content": "O"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}).encode())
    monkeypatch.setattr(llm, "_urlopen", fake_urlopen)
    p = llm.ProviderConfig(name="anthropic", base_url="https://api.anthropic.com", api_key="k-anthropic-123", model="claude-haiku-4-5")
    assert llm._call_anthropic(p, "hi", "sys") == "A"
    assert seen["url"].endswith("/v1/messages") and seen["h"]["x-api-key"] == "k-anthropic-123"
    assert seen["h"]["anthropic-version"] == "2023-06-01" and seen["h"]["user-agent"] == llm._USER_AGENT
    assert seen["body"]["system"] == "sys" and seen["body"]["model"] == "claude-haiku-4-5"
    p2 = llm.ProviderConfig(name="openai", base_url="https://api.openai.com/v1", api_key="k-openai-1234", model="gpt-4o")
    assert llm._call_openai_compat(p2, "hi", "sys") == "O"
    assert seen["url"] == "https://api.openai.com/v1/chat/completions" and seen["h"]["authorization"] == "Bearer k-openai-1234"


# ── analysis cost + context propagation ──

def make_analysis(db, profile, ws, content="graph TB\nA-->B\nA-->C"):
    a = Analysis(workspace_id=ws.id, author_id=profile.id, name="x", source_type="paste",
                 source_content=content, status="queued")
    db.add(a)
    db.commit()
    return a


def test_background_task_applies_byok_scope(client, db, auth_user, monkeypatch):
    profile, token, ws = auth_user
    add_key(client, H(token), provider="openai")
    own = Fake(reply=json.dumps({"findings": [], "score": 70}))
    monkeypatch.setitem(llm.DISPATCH, "openai", own)
    a = make_analysis(db, profile, ws)
    import app.database as dbmod
    monkeypatch.setattr(dbmod, "SessionLocal", lambda: db)
    from app.routers.analyses import _run_pipeline_task
    _run_pipeline_task(a.id)
    assert own.calls and all(c["key"] == SECRET and c["byok"] for c in own.calls)
    rows = db.query(LlmUsage).all()
    assert rows and all(r.analysis_id == a.id and r.user_id == profile.id and r.byok for r in rows)
    assert {"agent_analysis", "mediator"} <= {r.task for r in rows}
    r = client.get(f"/api/analyses/{a.id}/llm-cost", headers=H(token)).json()
    assert r["calls"] == len(rows) and r["total_cost_usd"] > 0
    assert {t["task"] for t in r["by_task"]} >= {"agent_analysis"} and r["by_tier"]


def test_plain_contextvar_does_not_leak_into_other_threads(db, user):
    """Documents why background tasks must enter llm_scope themselves."""
    import threading
    from app.services.llm_context import current_context
    seen = []
    with llm_scope(db, user[0]):
        t = threading.Thread(target=lambda: seen.append(current_context()))
        t.start()
        t.join()
        assert current_context() is not None
    assert seen == [None] and current_context() is None


def test_request_scope_applies_to_analysis_routes(client, db, auth_user, monkeypatch):
    profile, token, ws = auth_user
    add_key(client, H(token), provider="openai")
    own = Fake(reply="chat answer")
    monkeypatch.setitem(llm.DISPATCH, "openai", own)
    a = make_analysis(db, profile, ws)
    a.status = "ready"
    a.diagram_nodes = [{"id": "n1", "data": {"label": "API"}}]
    db.commit()
    r = client.post(f"/api/analyses/{a.id}/chat", json={"message": "hello?"}, headers=H(token))
    assert r.status_code == 200, r.text
    assert own.calls and own.calls[0]["byok"]
    row = db.query(LlmUsage).filter_by(task="chat").one()
    assert row.analysis_id == a.id
    assert client.get(f"/api/analyses/{a.id}/llm-cost", headers=H(token)).json()["calls"] >= 1


def test_llm_cost_access_rules(client, db, auth_user, other):
    profile, token, ws = auth_user
    a = make_analysis(db, profile, ws)
    assert client.get(f"/api/analyses/{a.id}/llm-cost", headers=other[1]).status_code == 404
    assert client.get(f"/api/analyses/{uuid.uuid4()}/llm-cost", headers=H(token)).status_code == 404
    assert client.get(f"/api/analyses/{a.id}/llm-cost", headers=H(token)).json() == {
        "total_cost_usd": 0, "calls": 0, "by_tier": [], "by_task": []}


def test_validation_error_does_not_echo_key(client, user):
    r = add_key(client, user[1], key="bad key with spaces " + SECRET)
    assert r.status_code == 422 and SECRET not in r.text
    r = client.post("/api/llm/keys", json={"provider": "openai", "api_key": SECRET, "models": 5}, headers=user[1])
    assert r.status_code == 422 and SECRET not in r.text
