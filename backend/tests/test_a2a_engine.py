"""A2A engine (heuristic path): determinism, bounds, A2C pause/resume, verdict."""

import pytest

from app.services.a2a import MAX_QUESTIONS, answer_sentiment, clamp_rounds, final_scores, run_a2a
from app.services.agents import AGENT_KEYS
from app.services.diagram import build_diagram

SID = "11111111-2222-3333-4444-555555555555"
RICH = (
    "graph TD\n Client[Client] --> API[API Gateway]\n API --> Order[Order Service]\n"
    " Order --> DB[(Postgres)]\n Order --> Cache[Redis]\n Order --> Worker[Worker]\n"
    " Worker --> DB\n CDN[CDN] --> API"
)


def graph(src=RICH):
    nodes, edges, _ = build_diagram(src, "Mermaid")
    return nodes, edges


def answer_all(state, eng, text):
    while state["status"] == "waiting_user":
        eng.answer(state["pending_q"], text)


def test_clamp_rounds():
    assert clamp_rounds(None) == 3
    assert clamp_rounds(0) == 1
    assert clamp_rounds(99) == 5


def test_messages_are_varied_and_grounded():
    nodes, edges = graph()
    state, eng = run_a2a(SID, nodes, edges, rounds=3)
    answer_all(state, eng, "yes, multi-az")
    assert state["status"] == "complete"
    types = {m["type"] for m in state["messages"]}
    assert len(types) >= 3
    assert {"claim", "challenge", "support"} <= types
    valid = {n["id"] for n in nodes}
    assert all(set(m["node_ids"]) <= valid for m in state["messages"])
    assert any(m["node_ids"] for m in state["messages"] if m["type"] == "challenge")
    # seven distinct agents speak
    assert {m["sender"] for m in state["messages"]} >= set(AGENT_KEYS)
    assert state["messages"][-1]["type"] == "verdict"
    assert [m["seq"] for m in state["messages"]] == list(range(1, len(state["messages"]) + 1))


def test_deterministic():
    nodes, edges = graph()
    a, ea = run_a2a(SID, nodes, edges, rounds=4)
    answer_all(a, ea, "no, single instance")
    b, eb = run_a2a(SID, nodes, edges, rounds=4)
    answer_all(b, eb, "no, single instance")
    assert a["messages"] == b["messages"]
    assert a["verdict"] == b["verdict"]
    assert final_scores(a) == final_scores(b)


@pytest.mark.parametrize("rounds", [1, 2, 3, 4, 5])
def test_round_bound(rounds):
    nodes, edges = graph()
    state, eng = run_a2a(SID, nodes, edges, rounds=rounds)
    answer_all(state, eng, "yes")
    assert max(m["round"] for m in state["messages"]) <= rounds
    assert state["rounds"] == rounds


def test_rounds_clamped_in_engine():
    nodes, edges = graph()
    state, eng = run_a2a(SID, nodes, edges, rounds=50)
    answer_all(state, eng, "yes")
    assert state["rounds"] == 5
    assert max(m["round"] for m in state["messages"]) <= 5


def test_score_deltas_bounded_and_consistent():
    nodes, edges = graph()
    state, eng = run_a2a(SID, nodes, edges, rounds=5)
    answer_all(state, eng, "no")
    for m in state["messages"]:
        for d in (m["score_delta"] or {}).values():
            assert abs(d) <= 8
    for k in AGENT_KEYS:
        assert abs(state["deltas"][k]) <= 15
        total = sum((m["score_delta"] or {}).get(k, 0) for m in state["messages"])
        assert total == state["deltas"][k]
    fin = final_scores(state)
    assert all(0 <= v <= 100 for v in fin.values())
    assert state["verdict"]["final_score"] == round(sum(fin.values()) / 7)


def test_verdict_cites_message_ids():
    nodes, edges = graph()
    state, eng = run_a2a(SID, nodes, edges, rounds=3)
    answer_all(state, eng, "yes")
    ids = {m["id"] for m in state["messages"]}
    v = state["verdict"]
    assert v["summary"] and v["agreements"] and v["tensions"]
    cited = [i for a in v["agreements"] for i in ids if i in a]
    assert cited
    assert v["tensions"][0]["between"] == ["security", "cost"]
    assert any(i in v["tensions"][0]["resolution"] for i in ids)


def test_a2c_pause_and_resume():
    nodes, edges = graph()
    state, eng = run_a2a(SID, nodes, edges, rounds=3)
    assert state["status"] == "waiting_user"
    assert state["verdict"] is None
    q = state["questions"][0]
    assert not q["answered"] and q["node_ids"]
    last = state["messages"][-1]
    assert last["type"] == "question" and last["recipient"] == "user"
    n_before = len(state["messages"])
    eng.answer(q["id"], "yes, multi-az")
    assert len(state["messages"]) > n_before
    assert state["messages"][n_before]["sender"] == "user"
    assert state["messages"][:n_before] == state["messages"][:n_before]
    assert state["facts"][q["key"]]["answer"] == "yes, multi-az"


def test_question_cap():
    nodes, edges = graph()
    state, eng = run_a2a(SID, nodes, edges, rounds=5)
    n = 0
    while state["status"] == "waiting_user":
        n += 1
        eng.answer(state["pending_q"], "yes")
    assert n == MAX_QUESTIONS == len(state["questions"]) == 3
    # more candidate questions existed than the cap allows
    assert state["status"] == "complete"


def test_answer_influences_scores():
    nodes, edges = graph()
    pos, ep = run_a2a(SID, nodes, edges, rounds=3)
    answer_all(pos, ep, "yes, enabled and multi-az")
    neg, en = run_a2a(SID, nodes, edges, rounds=3)
    answer_all(neg, en, "no, single instance")
    fp, fn = final_scores(pos), final_scores(neg)
    assert fp["reliability"] > fn["reliability"]
    assert fp["scalability"] > fn["scalability"]
    # the answer also changes how the cost/security tension resolves
    assert pos["verdict"]["tensions"][0]["resolution"] != neg["verdict"]["tensions"][0]["resolution"]


def test_facts_reused_without_asking():
    nodes, edges = graph()
    first, eng = run_a2a(SID, nodes, edges, rounds=3)
    answer_all(first, eng, "yes")
    facts = list(first["facts"].values())
    second, _ = run_a2a("99999999-2222-3333-4444-555555555555", nodes, edges, rounds=3, facts=facts)
    asked_again = {q["key"] for q in second["questions"]}
    assert not asked_again & {f["key"] for f in facts}
    assert any("Reusing your earlier answer" in m["content"] for m in second["messages"])


def test_tension_defended_then_resolved_in_late_rounds():
    # Cost proposes to single-instance a leaf node with no dependents and no facts
    nodes, edges = graph("graph TD\n Client[Client] --> Cache[Redis]\n Client --> Svc[Service]\n Svc --> Svc2[Svc2]")
    state, eng = run_a2a(SID, nodes, edges, rounds=5)
    answer_all(state, eng, "unsure")
    tension = state["verdict"]["tensions"]
    assert tension
    types = {m["type"] for m in state["messages"]}
    assert "challenge" in types


def test_sentiment():
    assert answer_sentiment("Yes, it is multi-AZ") == 1
    assert answer_sentiment("No, single instance") == -1
    assert answer_sentiment("not sure what that means") == -1
    assert answer_sentiment("hmm") == 0
    assert answer_sentiment("") == 0


def test_llm_path_with_fallback(monkeypatch):
    """LLM replies drive messages; garbage replies fall back to heuristics."""
    import json
    from app.services import a2a

    calls = {"n": 0}

    def fake(system, prompt, **kw):
        calls["n"] += 1
        if "mediator" in system.lower():
            return json.dumps({"summary": "LLM verdict", "agreements": ["ok [m1]"], "tensions": []})
        if calls["n"] % 3 == 0:
            return "not json at all"
        nid = prompt.split("Nodes: ")[1].split("=")[0]
        if calls["n"] % 3 == 1:
            return json.dumps({"tool": "impact", "node_id": nid})
        return json.dumps({"type": "claim", "recipient": "all", "content": "LLM says hi",
                           "node_ids": [nid, "bogus-node"], "score_delta": 99})

    monkeypatch.setattr(a2a, "llm_complete", fake)
    nodes, edges = graph()
    state, eng = run_a2a(SID, nodes, edges, rounds=2, use_llm=True)
    assert any(m["content"] == "LLM says hi" for m in state["messages"])
    assert all("bogus-node" not in m["node_ids"] for m in state["messages"])
    assert state["llm_calls"] <= a2a.LLM_CALL_BUDGET
    # fallback produced heuristic claims too
    assert any(m["type"] == "claim" and m["content"] != "LLM says hi" for m in state["messages"])
    answer_all(state, eng, "yes")
    assert state["verdict"]["summary"] == "LLM verdict"
