"""LLM provider abstraction with complexity routing, BYOK and a usage ledger.

Providers: Ollama, Groq, NVIDIA NIM, OpenRouter, Gemini, HuggingFace, any
OpenAI-compatible endpoint, plus native OpenAI and Anthropic. A heuristic
fallback (None return) applies when nothing answers.

Order of attempts per call: the user's BYOK keys first (when an llm_scope is
active), then platform env providers (unless the user set byok_only). Each
attempt uses the tier-appropriate model chosen by app.services.llm_router.
Every real provider call is recorded in the llm_usage ledger (no prompts/keys).
"""

import dataclasses
import hashlib
import json
import logging
import os
import time
import urllib.request
import urllib.error
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Callable

from app.services import llm_router
from app.services.llm_context import current_context, record_usage
from app.services.secret_store import redact

# ---------------------------------------------------------------------------
# Optional Redis cache — only activated when REDIS_URL env var is set and the
# redis library is installed.  Import failures are silenced; the service
# degrades gracefully to uncached mode.
# ---------------------------------------------------------------------------
try:
    import redis as _redis_module  # type: ignore[import]
    _REDIS_AVAILABLE = True
except ImportError:
    _redis_module = None  # type: ignore[assignment]
    _REDIS_AVAILABLE = False

_redis_client = None

_logger = logging.getLogger(__name__)


def _get_redis():
    """Return a live Redis client, or None if unavailable / not configured."""
    global _redis_client
    if not _REDIS_AVAILABLE:
        return None
    redis_url = os.environ.get("REDIS_URL")
    if not redis_url:
        return None
    if _redis_client is None:
        _redis_client = _redis_module.from_url(redis_url, decode_responses=True)
    return _redis_client


def _cache_key(provider_name: str, model: str, system: str, prompt: str, namespace: str = "") -> str:
    """SHA-256 of provider, tier:model, system, prompt (+ per-user namespace for BYOK)."""
    raw = f"{namespace}:{provider_name}:{model}:{system}:{prompt}"
    return hashlib.sha256(raw.encode()).hexdigest()


# Groq (and some others) sit behind Cloudflare, which blocks urllib's default
# "Python-urllib/x.y" User-Agent with HTTP 403 (Cloudflare error 1010).
_USER_AGENT = "archmind-ai/1.0"
ANTHROPIC_VERSION = "2023-06-01"


@dataclass
class ProviderConfig:
    name: str
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    vision_model: str | None = None  # multimodal model for image inputs
    byok: bool = False
    key_id: str | None = None
    models: dict | None = None       # BYOK per-tier model overrides

    def __repr__(self) -> str:  # never expose the key
        return f"ProviderConfig(name={self.name!r}, byok={self.byok})"


DEFAULT_BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "openrouter": "https://openrouter.ai/api/v1",
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "huggingface": "https://api-inference.huggingface.co/models",
}

# Kept for backward compatibility; the router owns the real tables now.
DEFAULT_VISION_MODELS = {k: v for k, v in llm_router.VISION_MODELS.items() if v}

# Default fallback order — overridable via LLM_PROVIDER_ORDER env var.
DEFAULT_PROVIDER_ORDER = [
    "groq", "nvidia", "openrouter", "gemini",
    "openai-compatible", "ollama", "huggingface", "openai", "anthropic",
]


def _provider_order() -> list[str]:
    raw = os.environ.get("LLM_PROVIDER_ORDER", "")
    order = [p.strip().lower() for p in raw.split(",") if p.strip()]
    if not order:
        return DEFAULT_PROVIDER_ORDER
    for name in DEFAULT_PROVIDER_ORDER:
        if name not in order:
            order.append(name)
    return order


def _discover_providers() -> dict[str, ProviderConfig]:
    """Build a name -> config map of every platform provider the env has credentials for."""
    found: dict[str, ProviderConfig] = {}
    env = os.environ

    if env.get("OLLAMA_BASE_URL"):
        found["ollama"] = ProviderConfig(name="ollama", base_url=env["OLLAMA_BASE_URL"].rstrip("/"))
    if env.get("GROQ_API_KEY"):
        found["groq"] = ProviderConfig(name="groq", base_url=DEFAULT_BASE_URLS["groq"], api_key=env["GROQ_API_KEY"])
    if env.get("NVIDIA_API_KEY"):
        found["nvidia"] = ProviderConfig(
            name="nvidia", base_url=env.get("NVIDIA_BASE_URL", DEFAULT_BASE_URLS["nvidia"]).rstrip("/"),
            api_key=env["NVIDIA_API_KEY"])
    if env.get("OPENROUTER_API_KEY"):
        found["openrouter"] = ProviderConfig(
            name="openrouter", base_url=DEFAULT_BASE_URLS["openrouter"], api_key=env["OPENROUTER_API_KEY"])
    if env.get("GEMINI_API_KEY"):
        found["gemini"] = ProviderConfig(
            name="gemini", base_url=env.get("GEMINI_BASE_URL", DEFAULT_BASE_URLS["gemini"]).rstrip("/"),
            api_key=env["GEMINI_API_KEY"])
    if env.get("HF_API_KEY"):
        found["huggingface"] = ProviderConfig(
            name="huggingface", base_url=DEFAULT_BASE_URLS["huggingface"], api_key=env["HF_API_KEY"])
    if env.get("OPENAI_API_KEY"):
        if env.get("OPENAI_BASE_URL", "").startswith("http"):
            found["openai-compatible"] = ProviderConfig(
                name="openai-compatible", base_url=env["OPENAI_BASE_URL"].rstrip("/"), api_key=env["OPENAI_API_KEY"])
        else:
            found["openai"] = ProviderConfig(name="openai", base_url=DEFAULT_BASE_URLS["openai"], api_key=env["OPENAI_API_KEY"])
    if env.get("ANTHROPIC_API_KEY"):
        found["anthropic"] = ProviderConfig(
            name="anthropic", base_url=env.get("ANTHROPIC_BASE_URL", DEFAULT_BASE_URLS["anthropic"]).rstrip("/"),
            api_key=env["ANTHROPIC_API_KEY"])

    for name, cfg in found.items():
        cfg.model = llm_router.model_for(name, "standard")
        cfg.vision_model = llm_router.model_for(name, "standard", vision=True)
    return found


def _init_providers() -> list[ProviderConfig]:
    """Platform providers discovered from the environment, ordered by priority."""
    found = _discover_providers()
    return [found[name] for name in _provider_order() if name in found]


def configured_providers() -> list[dict[str, str]]:
    """Public-safe provider summary for status endpoints (never exposes keys)."""
    return [
        {"name": p.name, "model": p.model or "", "vision_model": p.vision_model or ""}
        for p in _init_providers()
    ]


# ── Call metadata (token usage / error status) captured per provider call ──

_meta: ContextVar[dict | None] = ContextVar("llm_call_meta", default=None)


def _note(**kw) -> None:
    m = _meta.get()
    if m is not None:
        m.update(kw)


def _fail(e: Exception, p: ProviderConfig, label: str) -> None:
    """Log a provider failure with secrets stripped; record the HTTP status."""
    status = e.code if isinstance(e, urllib.error.HTTPError) else None
    text = redact(f"{type(e).__name__}: {e}"[:300], [p.api_key or ""])
    _note(status=status, error=text)
    _logger.warning("LLM call failed", extra={"provider": label, "error": text})


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a provider redirect: a validated URL must not bounce to an internal host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _urlopen(req, timeout: int):
    """Open a single URL with redirects disabled (tests patch this helper)."""
    opener = urllib.request.build_opener(_NoRedirect)
    return opener.open(req, timeout=timeout)


def _post(url: str, body: dict, headers: dict, timeout: int, p: ProviderConfig) -> dict:
    h = {"Content-Type": "application/json", "User-Agent": _USER_AGENT}
    h.update(headers)
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h, method="POST")
    with _urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _bearer(p: ProviderConfig) -> dict:
    return {"Authorization": f"Bearer {p.api_key}"} if p.api_key else {}


def _openai_text(data: dict) -> str | None:
    _note(tokens_in=(data.get("usage") or {}).get("prompt_tokens"),
          tokens_out=(data.get("usage") or {}).get("completion_tokens"))
    return data.get("choices", [{}])[0].get("message", {}).get("content")


def _call_ollama(p: ProviderConfig, prompt: str, system: str) -> str | None:
    try:
        data = _post(f"{p.base_url}/api/generate", {
            "model": p.model or "qwen2.5:7b", "prompt": prompt, "system": system, "stream": False,
            "options": {"temperature": 0.3, "num_predict": 2048},
        }, {}, 60, p)
        _note(tokens_in=data.get("prompt_eval_count"), tokens_out=data.get("eval_count"))
        return data.get("response")
    except Exception as e:
        _fail(e, p, "ollama")
        return None


def _call_openai_compat(p: ProviderConfig, prompt: str, system: str) -> str | None:
    try:
        data = _post(f"{p.base_url}/chat/completions", {
            "model": p.model or "gpt-4o-mini",
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": 0.3, "max_tokens": 2048,
        }, _bearer(p), 60, p)
        return _openai_text(data)
    except Exception as e:
        _fail(e, p, "openai_compat")
        return None


def _anthropic_headers(p: ProviderConfig) -> dict:
    return {"x-api-key": p.api_key or "", "anthropic-version": ANTHROPIC_VERSION}


def _anthropic_text(data: dict) -> str | None:
    u = data.get("usage") or {}
    _note(tokens_in=u.get("input_tokens"), tokens_out=u.get("output_tokens"))
    text = "".join(b.get("text", "") for b in data.get("content") or [] if b.get("type") == "text")
    return text or None


def _call_anthropic(p: ProviderConfig, prompt: str, system: str) -> str | None:
    try:
        data = _post(f"{p.base_url}/v1/messages", {
            "model": p.model, "max_tokens": 2048, "temperature": 0.3, "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }, _anthropic_headers(p), 60, p)
        return _anthropic_text(data)
    except Exception as e:
        _fail(e, p, "anthropic")
        return None


def _call_huggingface(p: ProviderConfig, prompt: str, system: str) -> str | None:
    try:
        data = _post(f"{p.base_url}/{p.model}", {
            "inputs": f"{system}\n\n{prompt}",
            "parameters": {"temperature": 0.3, "max_new_tokens": 1024},
        }, _bearer(p), 120, p)
        if isinstance(data, list) and len(data) > 0:
            return data[0].get("generated_text", "")
        return None
    except Exception as e:
        _fail(e, p, "huggingface")
        return None


def _gemini_text(data: dict) -> str | None:
    u = data.get("usageMetadata") or {}
    _note(tokens_in=u.get("promptTokenCount"), tokens_out=u.get("candidatesTokenCount"))
    candidates = data.get("candidates", [])
    if not candidates:
        return None
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(part.get("text", "") for part in parts) or None


def _call_gemini(p: ProviderConfig, prompt: str, system: str) -> str | None:
    try:
        # Key goes in a header, not the URL, so it never shows up in URLs/errors.
        data = _post(f"{p.base_url}/models/{p.model}:generateContent", {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 2048},
        }, {"x-goog-api-key": p.api_key or ""}, 60, p)
        return _gemini_text(data)
    except Exception as e:
        _fail(e, p, "gemini")
        return None


# ── Vision (multimodal) callers — accept a base64 image alongside the prompt ──

def _call_openai_compat_vision(p: ProviderConfig, prompt: str, system: str, image_b64: str, mime: str) -> str | None:
    try:
        data = _post(f"{p.base_url}/chat/completions", {
            "model": p.vision_model or p.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
                ]},
            ],
            "temperature": 0.2, "max_tokens": 2048,
        }, _bearer(p), 90, p)
        return _openai_text(data)
    except Exception as e:
        _fail(e, p, "openai_compat_vision")
        return None


def _call_anthropic_vision(p: ProviderConfig, prompt: str, system: str, image_b64: str, mime: str) -> str | None:
    try:
        data = _post(f"{p.base_url}/v1/messages", {
            "model": p.vision_model or p.model, "max_tokens": 2048, "temperature": 0.2, "system": system,
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": mime, "data": image_b64}},
                {"type": "text", "text": prompt},
            ]}],
        }, _anthropic_headers(p), 90, p)
        return _anthropic_text(data)
    except Exception as e:
        _fail(e, p, "anthropic_vision")
        return None


def _call_gemini_vision(p: ProviderConfig, prompt: str, system: str, image_b64: str, mime: str) -> str | None:
    try:
        data = _post(f"{p.base_url}/models/{p.vision_model or p.model}:generateContent", {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [
                {"inline_data": {"mime_type": mime, "data": image_b64}},
                {"text": prompt},
            ]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048},
        }, {"x-goog-api-key": p.api_key or ""}, 90, p)
        return _gemini_text(data)
    except Exception as e:
        _fail(e, p, "gemini_vision")
        return None


def _call_ollama_vision(p: ProviderConfig, prompt: str, system: str, image_b64: str, mime: str) -> str | None:
    try:
        data = _post(f"{p.base_url}/api/generate", {
            "model": p.vision_model or p.model, "prompt": prompt, "system": system,
            "images": [image_b64], "stream": False,
            "options": {"temperature": 0.2, "num_predict": 2048},
        }, {}, 120, p)
        _note(tokens_in=data.get("prompt_eval_count"), tokens_out=data.get("eval_count"))
        return data.get("response")
    except Exception as e:
        _fail(e, p, "ollama_vision")
        return None


# OpenAI-compatible providers (Groq, NVIDIA NIM, OpenRouter, OpenAI, generic) share one caller.
DISPATCH: dict[str, Callable[[ProviderConfig, str, str], str | None]] = {
    "ollama": _call_ollama,
    "groq": _call_openai_compat,
    "nvidia": _call_openai_compat,
    "openrouter": _call_openai_compat,
    "openai": _call_openai_compat,
    "anthropic": _call_anthropic,
    "gemini": _call_gemini,
    "openai-compatible": _call_openai_compat,
    "huggingface": _call_huggingface,
}

# Vision-capable providers only (HuggingFace inference API path omitted).
VISION_DISPATCH: dict[str, Callable[[ProviderConfig, str, str, str, str], str | None]] = {
    "groq": _call_openai_compat_vision,
    "nvidia": _call_openai_compat_vision,
    "openrouter": _call_openai_compat_vision,
    "openai": _call_openai_compat_vision,
    "openai-compatible": _call_openai_compat_vision,
    "anthropic": _call_anthropic_vision,
    "gemini": _call_gemini_vision,
    "ollama": _call_ollama_vision,
}


def _extract_json(text: str) -> dict | None:
    """Strip markdown fences / prose and parse the first JSON object."""
    cleaned = text.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    if cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    cleaned = cleaned.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Fall back to the outermost {...} span if the model added stray text.
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                return None
        return None


# ── Routing + execution ────────────────────────────────────────────────────

def _candidates(ctx) -> list[ProviderConfig]:
    """BYOK providers first (tier-appropriate model chosen later), then platform ones."""
    out: list[ProviderConfig] = []
    if ctx is not None:
        from app.config import get_settings
        from app.services.url_guard import validate_base_url
        for b in ctx.byok_providers:
            if b.key_id and b.key_id in ctx.invalidated_keys:
                continue  # proven invalid earlier in this scope: don't retry it
            base = b.base_url or DEFAULT_BASE_URLS.get(b.name)
            if not base:
                continue
            if b.base_url:
                try:  # re-check at use time (DNS can change after the key was saved)
                    base = validate_base_url(b.name, b.base_url, get_settings().dev_mode)
                except ValueError:
                    continue
            out.append(ProviderConfig(name=b.name, base_url=base.rstrip("/"), api_key=b.api_key,
                                      byok=True, key_id=b.key_id, models=b.models))
    if not (ctx is not None and ctx.byok_only):
        out += _init_providers()
    return out


def _attempt(ctx, cand: ProviderConfig, base: str, task: str, vision: bool,
             call: Callable[[ProviderConfig], str | None], in_chars: int):
    """One provider call: pick tier/model, call, record the ledger row. -> (result, tier, model)"""
    tier, _ = llm_router.apply_budget(base, ctx.budget if ctx else None, cand.byok)
    model = llm_router.model_for(cand.name, tier, cand.models, vision=vision, byok=cand.byok)
    if not model:
        return None, tier, None
    p = dataclasses.replace(cand, model=model, vision_model=model if vision else cand.vision_model)
    meta: dict = {}
    tok = _meta.set(meta)
    t0 = time.perf_counter()
    try:
        result = call(p)
    finally:
        _meta.reset(tok)
    latency = int((time.perf_counter() - t0) * 1000)
    ok = result is not None
    tin = int(meta.get("tokens_in") or (in_chars // 4)) if ok else 0
    tout = int(meta.get("tokens_out") or (len(result) // 4)) if ok else 0
    cost = llm_router.estimate_cost(cand.name, model, tin, tout) if ok else 0.0
    heavy_model = llm_router.model_for(cand.name, "heavy", cand.models, vision=vision, byok=cand.byok)
    heavy_cost = llm_router.estimate_cost(cand.name, heavy_model, tin, tout) if ok else 0.0
    record_usage(ctx, provider=cand.name, model=model, tier=tier, task=task, tokens_in=tin,
                 tokens_out=tout, cost=cost, heavy_cost=heavy_cost, byok=cand.byok, latency_ms=latency,
                 ok=ok, key_id=cand.key_id, invalid_key=meta.get("status") in (401, 403))
    return result, tier, model


def _sizes(ctx, graph) -> tuple[int, int]:
    if graph:
        return int(graph[0]), int(graph[1])
    return (ctx.node_count, ctx.edge_count) if ctx else (0, 0)


def llm_complete(system: str, prompt: str, task: str | None = None,
                 graph: tuple[int, int] | None = None) -> str | None:
    """Text completion with BYOK-first routing and provider fallback.

    `task` is the task kind (see llm_router.TASK_WEIGHTS); default comes from the
    active llm_scope, else 'standard'. `graph` = (node_count, edge_count) feeds the
    complexity score. Any failure falls through to the next provider; None means
    nothing answered (callers then use their heuristic fallback).

    Responses are cached in Redis (TTL 24 h) when REDIS_URL is set; the key includes
    provider, tier:model and (for BYOK) the user, so tiers never share entries.
    """
    ctx = current_context()
    task = task or (ctx.task if ctx else None) or "standard"
    cands = _candidates(ctx)
    if not cands:
        return None
    nodes, edges = _sizes(ctx, graph)
    chars = len(system) + len(prompt)
    cost_mode = ctx.cost_mode if ctx else "auto"
    base, _ = llm_router.base_tier(task, nodes, edges, chars, cost_mode)

    first = cands[0]
    ftier, _ = llm_router.apply_budget(base, ctx.budget if ctx else None, first.byok)
    fmodel = llm_router.model_for(first.name, ftier, first.models, byok=first.byok)
    ns = f"user:{ctx.user_id}" if (first.byok and ctx) else ""
    key = _cache_key(first.name, f"{ftier}:{fmodel}", system, prompt, ns)

    rc = _get_redis()
    if rc is not None:
        try:
            cached = rc.get(key)
            if cached is not None:
                _logger.debug("llm_cache_hit", extra={"key_prefix": key[:16]})
                return cached
        except Exception as exc:
            _logger.warning("llm_cache_error", extra={"error": redact(str(exc))})
            rc = None

    for cand in cands:
        fn = DISPATCH.get(cand.name)
        if fn is None:
            continue
        if cand.byok and cand.key_id and ctx is not None and cand.key_id in ctx.invalidated_keys:
            continue
        result, _t, _m = _attempt(ctx, cand, base, task, False, lambda p, fn=fn: fn(p, prompt, system), chars)
        if result is not None:
            # Cache only under the identity used to build the read key. A fallback
            # answer must not poison the preferred provider's cache entry.
            if rc is not None and cand is first:
                try:
                    rc.set(key, result, ex=86400)
                except Exception as exc:
                    _logger.warning("llm_cache_error", extra={"error": redact(str(exc))})
            return result
    return None


def llm_vision_complete(system: str, prompt: str, image_bytes: bytes, mime: str = "image/png",
                        task: str = "vision_extraction") -> str | None:
    """Multimodal completion with the same BYOK-first / fallback semantics as text."""
    import base64

    ctx = current_context()
    task = task or "vision_extraction"
    cands = _candidates(ctx)
    if not cands:
        return None
    nodes, edges = _sizes(ctx, None)
    chars = len(system) + len(prompt)
    base, _ = llm_router.base_tier(task, nodes, edges, chars, ctx.cost_mode if ctx else "auto")
    image_b64 = base64.b64encode(image_bytes).decode()
    for cand in cands:
        fn = VISION_DISPATCH.get(cand.name)
        if fn is None:
            continue
        if cand.byok and cand.key_id and ctx is not None and cand.key_id in ctx.invalidated_keys:
            continue
        if not cand.byok and not cand.vision_model:
            continue
        result, _t, _m = _attempt(
            ctx, cand, base, task, True,
            lambda p, fn=fn: fn(p, prompt, system, image_b64, mime), chars)
        if result is not None:
            return result
    return None


# ── Key validation (injectable: tests monkeypatch llm.validate_key) ─────────

def validate_key(provider: str, api_key: str, base_url: str | None = None,
                 models: dict | None = None) -> dict:
    """Minimal live call. -> {status: 'ok'|'rejected'|'unreachable', latency_ms, error}."""
    fn = DISPATCH.get(provider)
    base = base_url or DEFAULT_BASE_URLS.get(provider)
    if fn is None or not base:
        return {"status": "unreachable", "latency_ms": 0, "error": "provider not callable"}
    model = llm_router.model_for(provider, "light", models, byok=True)
    p = ProviderConfig(name=provider, base_url=base.rstrip("/"), api_key=api_key, model=model, byok=True)
    meta: dict = {}
    tok = _meta.set(meta)
    t0 = time.perf_counter()
    try:
        res = fn(p, "Reply with the single word OK.", "You are a connectivity check.")
    finally:
        _meta.reset(tok)
    latency = int((time.perf_counter() - t0) * 1000)
    if res is not None:
        return {"status": "ok", "latency_ms": latency, "error": None}
    st = meta.get("status")
    err = redact(str(meta.get("error") or "no response"), [api_key])
    if st in (401, 403):
        return {"status": "rejected", "latency_ms": latency, "error": "key rejected by provider"}
    if st == 429:  # rate limited: the key itself is valid
        return {"status": "ok", "latency_ms": latency, "error": None}
    return {"status": "unreachable", "latency_ms": latency, "error": err}


_VISION_EXTRACT_SYSTEM = (
    "You are an architecture diagram parser. Read the diagram image and extract its "
    "components (nodes) and the connections between them (edges). Be precise; use the "
    "labels shown in the image."
)


def llm_vision_extract_graph(image_bytes: bytes, mime: str = "image/png") -> tuple[list[dict], list[dict]] | None:
    """Extract architecture nodes/edges from a diagram image via a vision model.

    Returns graph in the pipeline's node/edge shape, or None if no vision provider
    answered (caller then falls back to the sample graph).
    """
    prompt = (
        "Extract the architecture as JSON only, no prose:\n"
        '{"nodes": [{"id": "<short_id>", "label": "<component name>"}], '
        '"edges": [{"source": "<node id>", "target": "<node id>"}]}\n'
        "Use concise lowercase ids derived from labels (e.g. 'api', 'db'). "
        "Only include edges between ids you listed in nodes."
    )
    result = llm_vision_complete(_VISION_EXTRACT_SYSTEM, prompt, image_bytes, mime, task="vision_extraction")
    if not result:
        return None
    data = _extract_json(result)
    if not data:
        return None

    raw_nodes = data.get("nodes") or []
    raw_edges = data.get("edges") or []
    if not raw_nodes:
        return None

    nodes: list[dict] = []
    seen_ids: set[str] = set()
    for i, n in enumerate(raw_nodes):
        rid = str(n.get("id") or n.get("label") or f"node{i}").strip()
        if not rid or rid in seen_ids:
            continue
        seen_ids.add(rid)
        nodes.append({
            "id": f"n-{rid}",
            "data": {"label": str(n.get("label") or rid).strip()},
            "position": {"x": 40 + (len(nodes) % 3) * 200, "y": 60 + (len(nodes) // 3) * 140},
        })

    edges: list[dict] = []
    for e in raw_edges:
        src, tgt = str(e.get("source", "")).strip(), str(e.get("target", "")).strip()
        if src in seen_ids and tgt in seen_ids:
            edges.append({"id": f"e{len(edges)}", "source": f"n-{src}", "target": f"n-{tgt}"})

    return nodes, edges


AGENT_SYSTEM_PROMPTS: dict[str, str] = {
    "scalability": (
        "You are a systems scalability expert. Analyze the architecture diagram and identify "
        "scalability bottlenecks, horizontal scaling opportunities, and capacity risks. "
        "Return findings as JSON array with: agent (string), severity (low|medium|high|critical), "
        "title, summary, recommendation, node_id (or null). Score 0-100."
    ),
    "security": (
        "You are a security architect. Audit the architecture for authentication, authorization, "
        "network exposure, secret management, and threat surface risks. "
        "Return findings as JSON array with: agent (string), severity (low|medium|high|critical), "
        "title, summary, recommendation, node_id (or null). Score 0-100."
    ),
    "reliability": (
        "You are a Site Reliability Engineer. Evaluate failure modes, redundancy, SLAs/SLOs, "
        "disaster recovery, and retry/backoff patterns in the architecture. "
        "Return findings as JSON array with: agent (string), severity (low|medium|high|critical), "
        "title, summary, recommendation, node_id (or null). Score 0-100."
    ),
    "performance": (
        "You are a performance engineer. Analyze latency, caching strategy, query patterns, "
        "hot paths, and throughput bottlenecks in the diagram. "
        "Return findings as JSON array with: agent (string), severity (low|medium|high|critical), "
        "title, summary, recommendation, node_id (or null). Score 0-100."
    ),
    "cost": (
        "You are a FinOps specialist. Estimate infrastructure costs, identify idle waste, "
        "right-sizing opportunities, and suggest savings. "
        "Return findings as JSON array with: agent (string), severity (low|medium|high|critical), "
        "title, summary, recommendation, node_id (or null). Score 0-100."
    ),
    "maintainability": (
        "You are a software architecture quality analyst. Review modularity, coupling, cohesion, "
        "documentation ownership, and developer experience of the architecture. "
        "Return findings as JSON array with: agent (string), severity (low|medium|high|critical), "
        "title, summary, recommendation, node_id (or null). Score 0-100."
    ),
    "observability": (
        "You are an observability expert. Analyze logging, metrics, tracing, alerting, "
        "and monitoring coverage across the architecture. "
        "Return findings as JSON array with: agent (string), severity (low|medium|high|critical), "
        "title, summary, recommendation, node_id (or null). Score 0-100."
    ),
}


def llm_agent_analyze(agent_key: str, node_labels: list[str], edge_descriptions: list[str], node_count: int, edge_count: int) -> tuple[list[dict], int] | None:
    system = AGENT_SYSTEM_PROMPTS.get(agent_key, "")
    if not system:
        return None

    prompt = (
        f"Analyze this architecture diagram:\n"
        f"Components: {', '.join(node_labels) if node_labels else 'none listed'}\n"
        f"Connections: {'; '.join(edge_descriptions[:20]) if edge_descriptions else 'none listed'}\n"
        f"Total nodes: {node_count}, Total edges: {edge_count}\n\n"
        f"Respond ONLY with valid JSON: {{\"findings\": [...], \"score\": <int 0-100>}}\n"
        f"Each finding: {{\"agent\": \"{agent_key}\", \"severity\": \"low|medium|high|critical\", "
        f"\"title\": \"...\", \"summary\": \"...\", \"recommendation\": \"...\", \"node_id\": null}}"
    )

    result = llm_complete(system, prompt, task="agent_analysis", graph=(node_count, edge_count))
    if not result:
        return None

    data = _extract_json(result)
    if data is None:
        return None
    return data.get("findings", []), data.get("score", 75)
