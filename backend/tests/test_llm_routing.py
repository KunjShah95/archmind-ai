"""Complexity routing, tier->model maps, budget downshift, price table."""
from dataclasses import dataclass

import pytest

from app.services import llm_router as r


@dataclass
class Cand:
    name: str
    byok: bool = False
    models: dict | None = None


@pytest.mark.parametrize("task,n,e,mode,tier", [
    ("chat", 5, 5, "auto", "light"),
    ("summary", 3, 2, "auto", "light"),
    ("doc_snippets", 8, 8, "auto", "light"),
    ("api_review", 5, 5, "auto", "light"),
    ("chat", 30, 30, "auto", "standard"),          # big graph pushes a light task up
    ("agent_analysis", 5, 5, "auto", "standard"),
    ("simulation", 10, 10, "auto", "standard"),
    ("iac_review", 10, 10, "auto", "standard"),
    ("db_review", 10, 10, "auto", "standard"),
    ("generator", 0, 0, "auto", "standard"),
    ("agent_analysis", 60, 60, "auto", "heavy"),   # huge graph
    ("a2a_turn", 10, 10, "auto", "standard"),
    ("a2a_turn", 30, 30, "auto", "heavy"),         # a2a LLM turns on big graphs
    ("mediator", 2, 1, "auto", "heavy"),
    ("redesign", 2, 1, "auto", "heavy"),
    ("a2a_verdict", 2, 1, "auto", "heavy"),
    ("debate", 2, 1, "auto", "heavy"),
    ("executive_report", 2, 1, "auto", "heavy"),
    ("vision_extraction", 0, 0, "auto", "heavy"),
    ("something-unknown", 5, 5, "auto", "standard"),
    ("mediator", 2, 1, "cheapest", "standard"),    # cheapest caps heavy
    ("chat", 2, 1, "cheapest", "light"),
    ("vision_extraction", 0, 0, "cheapest", "heavy"),  # unless vision
    ("chat", 2, 1, "quality", "heavy"),
    ("api_review", 2, 1, "quality", "heavy"),
])
def test_classification(task, n, e, mode, tier):
    d = r.classify(task, n, e, 800, mode)
    assert d.tier == tier
    assert d.reasons and task in d.reasons[0]


def test_long_prompt_raises_tier():
    assert r.classify("chat", 3, 3, 400).tier == "light"
    assert r.classify("chat", 3, 3, 40_000).tier == "standard"


def test_thresholds_configurable(monkeypatch):
    monkeypatch.setenv("LLM_ROUTER_STANDARD_THRESHOLD", "100")
    monkeypatch.setenv("LLM_ROUTER_HEAVY_THRESHOLD", "200")
    assert r.classify("mediator", 1, 1, 100).tier == "light"
    monkeypatch.setenv("LLM_ROUTER_HEAVY_THRESHOLD", "1")
    monkeypatch.setenv("LLM_ROUTER_STANDARD_THRESHOLD", "0.5")
    assert r.classify("chat", 1, 1, 100).tier == "heavy"


@pytest.mark.parametrize("spent,tier_in,expect", [
    (0.0, "heavy", "heavy"),
    (7.9, "heavy", "heavy"),
    (8.0, "heavy", "standard"),
    (8.0, "standard", "light"),
    (8.0, "light", "light"),
    (9.99, "heavy", "standard"),
    (10.0, "heavy", "light"),
    (50.0, "standard", "light"),
])
def test_budget_downshift_platform(spent, tier_in, expect):
    t, _ = r.apply_budget(tier_in, r.BudgetState(10.0, spent), byok=False)
    assert t == expect


def test_budget_never_blocks_byok_and_unset_budget():
    assert r.apply_budget("heavy", r.BudgetState(10.0, 99.0), byok=True)[0] == "heavy"
    assert r.apply_budget("heavy", r.BudgetState(None, 99.0), byok=False)[0] == "heavy"
    assert r.apply_budget("heavy", r.BudgetState(0, 99.0), byok=False)[0] == "heavy"


def test_classify_applies_budget_by_first_candidate():
    b = r.BudgetState(10.0, 10.0)
    plat = r.classify("mediator", 2, 1, 800, "auto", b, candidates=[Cand("gemini")])
    assert plat.tier == "light" and plat.model == "gemini-2.5-flash-lite" and not plat.byok
    own = r.classify("mediator", 2, 1, 800, "auto", b, candidates=[Cand("gemini", byok=True)])
    assert own.tier == "heavy" and own.model == "gemini-2.5-pro" and own.byok


@pytest.mark.parametrize("prov,light,std,heavy", [
    ("groq", "llama-3.1-8b-instant", "llama-3.3-70b-versatile", "llama-3.3-70b-versatile"),
    ("openai", "gpt-4o-mini", "gpt-4o-mini", "gpt-4o"),
    ("anthropic", "claude-haiku-4-5", "claude-sonnet-4-5", "claude-sonnet-4-5"),
    ("gemini", "gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"),
])
def test_tier_to_model(prov, light, std, heavy):
    assert (r.model_for(prov, "light"), r.model_for(prov, "standard"), r.model_for(prov, "heavy")) == (light, std, heavy)


def test_all_providers_have_three_tiers():
    for p, m in r.PROVIDER_MODELS.items():
        assert set(m) == {"light", "standard", "heavy"}, p


def test_model_overrides(monkeypatch):
    assert r.model_for("openai", "heavy", {"heavy": "my-model"}, byok=True) == "my-model"
    assert r.model_for("openai", "light", {"heavy": "my-model"}, byok=True) == "gpt-4o-mini"
    monkeypatch.setenv("LLM_MODEL_ANTHROPIC_HEAVY", "claude-x")
    assert r.model_for("anthropic", "heavy") == "claude-x"
    monkeypatch.setenv("GROQ_MODEL", "pinned")
    assert r.model_for("groq", "light") == "pinned"
    assert r.model_for("groq", "light", byok=True) == "llama-3.1-8b-instant"  # legacy env is platform-only


def test_vision_models():
    assert r.model_for("openai", "light", vision=True) == "gpt-4o-mini"
    assert r.model_for("anthropic", "light", vision=True) == "claude-sonnet-4-5"
    assert r.model_for("huggingface", "heavy", vision=True) is None
    d = r.classify("vision_extraction", 0, 0, 500, candidates=[Cand("openai")])
    assert d.model == "gpt-4o-mini"


def test_prices():
    assert r.estimate_cost("openai", "gpt-4o", 1_000_000, 1_000_000) == pytest.approx(12.5)
    assert r.estimate_cost("ollama", "qwen2.5:7b", 10**6, 10**6) == 0
    assert r.estimate_cost("openrouter", "x:free", 10**6, 10**6) == 0
    assert r.estimate_cost("anthropic", "claude-haiku-4-5", 10**6, 0) == pytest.approx(1.0)
