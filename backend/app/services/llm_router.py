"""Complexity-based LLM routing with cost awareness.

classify() picks a tier ('light' | 'standard' | 'heavy') from the task kind,
graph size and prompt size, then applies the user's cost mode and (platform keys
only) monthly budget; it also resolves provider/model and a cost estimate.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass, field

TIERS = ("light", "standard", "heavy")
COST_MODES = ("auto", "cheapest", "quality")

# ── Provider catalog ────────────────────────────────────────────────────────
# Default tier -> model per provider. Override with LLM_MODEL_<PROVIDER>_<TIER>
# (e.g. LLM_MODEL_ANTHROPIC_HEAVY). The legacy <PROVIDER>_MODEL env var, when set,
# pins every tier of that platform provider to that model.
PROVIDER_MODELS: dict[str, dict[str, str]] = {
    "groq": {"light": "llama-3.1-8b-instant", "standard": "llama-3.3-70b-versatile", "heavy": "llama-3.3-70b-versatile"},
    "openai": {"light": "gpt-4o-mini", "standard": "gpt-4o-mini", "heavy": "gpt-4o"},
    "anthropic": {"light": "claude-haiku-4-5", "standard": "claude-sonnet-4-5", "heavy": "claude-sonnet-4-5"},
    "gemini": {"light": "gemini-2.5-flash-lite", "standard": "gemini-2.5-flash", "heavy": "gemini-2.5-pro"},
    "openrouter": {
        "light": "meta-llama/llama-3.1-8b-instruct:free",
        "standard": "meta-llama/llama-3.3-70b-instruct:free",
        "heavy": "meta-llama/llama-3.3-70b-instruct:free",
    },
    "nvidia": {"light": "meta/llama-3.1-8b-instruct", "standard": "meta/llama-3.3-70b-instruct", "heavy": "meta/llama-3.3-70b-instruct"},
    "ollama": {"light": "qwen2.5:7b", "standard": "qwen2.5:7b", "heavy": "qwen2.5:7b"},
    "huggingface": {
        "light": "mistralai/Mistral-7B-Instruct-v0.3",
        "standard": "mistralai/Mixtral-8x7B-Instruct-v0.1",
        "heavy": "mistralai/Mixtral-8x7B-Instruct-v0.1",
    },
    "openai-compatible": {"light": "gpt-4o-mini", "standard": "gpt-4o-mini", "heavy": "gpt-4o-mini"},
}

# Vision-capable model per provider (override <PROVIDER>_VISION_MODEL). None = no vision.
VISION_MODELS: dict[str, str | None] = {
    "groq": "meta-llama/llama-4-scout-17b-16e-instruct",
    "nvidia": "meta/llama-4-scout-17b-16e-instruct",
    "openrouter": "meta-llama/llama-3.2-11b-vision-instruct:free",
    "gemini": "gemini-2.5-flash",
    "ollama": "llama3.2-vision",
    "openai-compatible": "gpt-4o-mini",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-sonnet-4-5",
    "huggingface": None,
}

PROVIDER_LABELS = {
    "groq": "Groq", "openai": "OpenAI", "anthropic": "Anthropic", "gemini": "Google Gemini",
    "openrouter": "OpenRouter", "nvidia": "NVIDIA NIM", "ollama": "Ollama (self-hosted)",
    "huggingface": "Hugging Face", "openai-compatible": "OpenAI-compatible endpoint",
}
REQUIRES_BASE_URL = {"ollama", "openai-compatible"}

# Real-time LLM pricing: USD per 1M tokens (input, output), refreshed from the
# provider when possible. Free / self-hosted models are 0. Update as vendors
# change pricing — live OpenRouter prices override these defaults.
MODEL_PRICES: dict[str, tuple[float, float]] = {
    "llama-3.1-8b-instant": (0.05, 0.08),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "meta-llama/llama-4-scout-17b-16e-instruct": (0.11, 0.34),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-pro": (1.25, 10.00),
}
PROVIDER_DEFAULT_PRICE: dict[str, tuple[float, float]] = {
    "groq": (0.59, 0.79), "openai": (2.50, 10.00), "anthropic": (3.00, 15.00),
    "gemini": (0.30, 2.50), "openrouter": (0.0, 0.0), "nvidia": (0.0, 0.0),
    "ollama": (0.0, 0.0), "huggingface": (0.0, 0.0), "openai-compatible": (0.15, 0.60),
}


def model_for(provider: str, tier: str, overrides: dict | None = None, vision: bool = False,
              byok: bool = False) -> str | None:
    """Resolve the model for provider+tier. Per-key overrides win, then env, then defaults."""
    if tier not in TIERS:
        tier = "standard"
    if vision:
        if overrides and overrides.get("vision"):
            return overrides["vision"]
        env = os.environ.get(f"{provider.upper().replace('-', '_')}_VISION_MODEL")
        return env or VISION_MODELS.get(provider)
    if overrides and overrides.get(tier):
        return overrides[tier]
    if not byok:
        env = os.environ.get(f"LLM_MODEL_{provider.upper().replace('-', '_')}_{tier.upper()}")
        if env:
            return env
        legacy = os.environ.get(f"{provider.upper().replace('-', '_')}_MODEL")
        if legacy:
            return legacy
    else:
        env = os.environ.get(f"LLM_MODEL_{provider.upper().replace('-', '_')}_{tier.upper()}")
        if env:
            return env
    return (PROVIDER_MODELS.get(provider) or PROVIDER_MODELS["openai-compatible"])[tier]


# Live pricing (OpenRouter) — refreshed on a short TTL so cost estimates use
# current vendor pricing instead of stale hardcoded numbers. Falls back to the
# curated MODEL_PRICES below whenever the provider is unreachable.
LIVE_PRICES_TTL_SECONDS = 3600
_live_prices: dict[str, tuple[float, float]] = {}
_live_prices_ts: float = 0.0


def _norm_model(model: str) -> str:
    """Strip a provider prefix ('openai/gpt-4o' -> 'gpt-4o') so price keys line up."""
    return model.split("/", 1)[1] if "/" in model else model


def _live_openrouter_prices() -> dict[str, tuple[float, float]]:
    """Fetch live USD-per-1M-token pricing from OpenRouter, cached for an hour."""
    global _live_prices, _live_prices_ts
    now = time.monotonic()
    if _live_prices and (now - _live_prices_ts) < LIVE_PRICES_TTL_SECONDS:
        return _live_prices
    fetched: dict[str, tuple[float, float]] = {}
    try:
        api_key = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/models",
            headers={
                "Accept": "application/json",
                **({"Authorization": f"Bearer {api_key}"} if api_key else {}),
            },
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        for m in payload.get("data") or []:
            mid = (m.get("id") or "").strip()
            pricing = m.get("pricing") or {}
            try:
                pin = float(pricing.get("prompt") or 0.0)
                pout = float(pricing.get("completion") or 0.0)
            except (TypeError, ValueError):
                continue
            if mid:
                fetched[_norm_model(mid)] = (pin, pout)
        _live_prices = fetched
        _live_prices_ts = now
    except Exception:
        _live_prices = {}
        _live_prices_ts = now
    return _live_prices


def price_for(provider: str, model: str | None) -> tuple[float, float]:
    """USD per 1M tokens (input, output) for provider+model.

    OpenRouter prices are fetched live (cached ~1h) so estimates use current
    vendor pricing; other providers use the curated MODEL_PRICES table.
    Free / self-hosted models are 0.
    """
    if not model:
        return PROVIDER_DEFAULT_PRICE.get(provider, (0.0, 0.0))
    if model.endswith(":free") or provider == "ollama":
        return (0.0, 0.0)
    key = _norm_model(model)
    prices = _live_openrouter_prices() if provider == "openrouter" else MODEL_PRICES
    price = prices.get(key)
    if price is None:
        price = MODEL_PRICES.get(key, (0.0, 0.0))
    return price


def estimate_cost(provider: str, model: str | None, tokens_in: int, tokens_out: int) -> float:
    pin, pout = price_for(provider, model)
    return (tokens_in * pin + tokens_out * pout) / 1_000_000.0


# ── Task catalog ────────────────────────────────────────────────────────────
# task kind -> complexity weight. Score thresholds map weight(+size) to a tier.
TASK_WEIGHTS: dict[str, float] = {
    # light by default
    "chat": 1.0, "summary": 1.0, "doc_snippets": 1.0, "api_review": 1.5, "learning": 1.0,
    # standard by default
    "standard": 3.0, "agent_analysis": 3.0, "simulation": 3.0, "chaos": 3.0, "benchmark": 3.0,
    "iac_review": 3.0, "db_review": 3.0, "generator": 3.0, "pair_architect": 3.0, "a2a_turn": 3.5,
    # heavy by default
    "mediator": 6.0, "redesign": 6.0, "a2a_verdict": 6.0, "debate": 6.0, "executive_report": 6.0,
    "vision_extraction": 6.0,
}
TASK_KINDS = tuple(TASK_WEIGHTS)
VISION_TASKS = {"vision_extraction"}


def _f(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def thresholds() -> tuple[float, float]:
    """(standard_at, heavy_at): score >= standard_at -> standard, >= heavy_at -> heavy."""
    return _f("LLM_ROUTER_STANDARD_THRESHOLD", 2.5), _f("LLM_ROUTER_HEAVY_THRESHOLD", 6.0)


def complexity_score(task: str, node_count: int, edge_count: int, prompt_chars: int) -> float:
    weight = TASK_WEIGHTS.get(task, TASK_WEIGHTS["standard"])
    size_pts = min(4.0, max(0, node_count + edge_count) / _f("LLM_ROUTER_SIZE_DIVISOR", 20.0))
    tokens = max(0, prompt_chars) / 4.0
    prompt_pts = min(3.0, tokens / _f("LLM_ROUTER_PROMPT_TOKENS_DIVISOR", 2000.0))
    return weight + size_pts + prompt_pts


@dataclass
class BudgetState:
    monthly_budget_usd: float | None = None
    spent_usd: float = 0.0

    @property
    def ratio(self) -> float | None:
        if not self.monthly_budget_usd or self.monthly_budget_usd <= 0:
            return None
        return self.spent_usd / self.monthly_budget_usd


@dataclass
class RouteDecision:
    tier: str
    provider: str | None = None
    model: str | None = None
    reasons: list[str] = field(default_factory=list)
    est_in_tokens: int = 0
    est_out_tokens: int = 0
    est_cost_usd: float = 0.0
    byok: bool = False


def base_tier(task: str, node_count: int, edge_count: int, prompt_chars: int,
              cost_mode: str = "auto") -> tuple[str, list[str]]:
    """Tier from complexity + cost mode (no budget)."""
    reasons: list[str] = []
    score = complexity_score(task, node_count, edge_count, prompt_chars)
    std_at, heavy_at = thresholds()
    tier = "heavy" if score >= heavy_at else "standard" if score >= std_at else "light"
    reasons.append(f"task '{task}' on {node_count} nodes/{edge_count} edges, ~{prompt_chars // 4} prompt tokens "
                   f"-> complexity {score:.1f} -> {tier}")
    vision = task in VISION_TASKS
    if cost_mode == "quality":
        if tier != "heavy":
            reasons.append("cost mode 'quality': always heavy")
        tier = "heavy"
    elif cost_mode == "cheapest" and not vision and tier == "heavy":
        tier = "standard"
        reasons.append("cost mode 'cheapest': capped at standard")
    return tier, reasons


def apply_budget(tier: str, budget: BudgetState | None, byok: bool) -> tuple[str, list[str]]:
    """Downshift for platform keys when the monthly budget is nearly/fully spent."""
    if byok or budget is None or budget.ratio is None:
        return tier, []
    r = budget.ratio
    if r >= 1.0:
        return "light", [f"monthly budget exhausted ({r:.0%}): forced light"] if tier != "light" else []
    if r >= 0.8:
        down = {"heavy": "standard", "standard": "light", "light": "light"}[tier]
        return down, [f"monthly budget at {r:.0%}: downshifted {tier} -> {down}"] if down != tier else []
    return tier, []


def estimate_tokens(prompt_chars: int, tier: str) -> tuple[int, int]:
    tin = max(1, prompt_chars // 4)
    tout = {"light": 400, "standard": 900, "heavy": 1500}[tier]
    return tin, tout


def classify(task: str, node_count: int = 0, edge_count: int = 0, prompt_chars: int = 0,
             cost_mode: str = "auto", budget_state: BudgetState | None = None,
             candidates: list | None = None) -> RouteDecision:
    """Decide tier (and provider/model if `candidates` are given).

    `candidates` is an ordered list of objects with .name, .byok and .models
    (BYOK tier overrides); the first one is the provider the call would try first.
    """
    if cost_mode not in COST_MODES:
        cost_mode = "auto"
    tier, reasons = base_tier(task, node_count, edge_count, prompt_chars, cost_mode)
    first = candidates[0] if candidates else None
    byok = bool(first and getattr(first, "byok", False))
    tier, more = apply_budget(tier, budget_state, byok)
    reasons += more
    if byok and budget_state is not None and budget_state.ratio is not None and budget_state.ratio >= 0.8:
        reasons.append("BYOK key: monthly budget does not restrict your own keys")
    d = RouteDecision(tier=tier, reasons=reasons, byok=byok)
    d.est_in_tokens, d.est_out_tokens = estimate_tokens(prompt_chars, tier)
    if first is not None:
        vision = task in VISION_TASKS
        d.provider = first.name
        d.model = model_for(first.name, tier, getattr(first, "models", None), vision=vision, byok=byok)
        d.est_cost_usd = estimate_cost(first.name, d.model, d.est_in_tokens, d.est_out_tokens)
    return d
