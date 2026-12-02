"""API tests for A2A sessions, A2C answers, re-analysis and pipeline/debate prerequisites."""

import uuid

import pytest

from app.models import Analysis, Finding
from app.services.agents import AGENT_KEYS, AGENT_NAMES, run_single_agent
from app.services.diagram import build_diagram

RICH = (
    "graph TD\n Client[Client] --> API[API Gateway]\n API --> Order[Order Service]\n"
    " Order --> DB[(Postgres)]\n Order --> Cache[Redis]\n Order --> Worker[Worker]\n"
    " Worker --> DB\n CDN[CDN] --> API"
)


def hdr(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    """A2A work endpoints are rate limited in production; tests exercise many calls."""
    from app.limiter import limiter
    monkeypatch.setattr(limiter, "enabled", False)
    limiter.reset()


@pytest.fixture
def analysis(db, auth_user):
    profile, token, ws = auth_user
    nodes, edges, _ = build_diagram(RICH, "Mermaid")
    a = Analysis(workspace_id=ws.id, author_id=profile.id, name="A2A", source_type="paste",
                 source_content=RICH, status="ready", diagram_nodes=nodes, diagram_edges=edges,
                 scores={})
    db.add(a)
    db.commit()
    db.refresh(a)
    findings, scores = [], {}
    for key in AGENT_KEYS:
        fs, sc = run_single_agent(key, nodes, edges)
        scores[key] = sc
        for f in fs:
            db.add(Finding(analysis_id=a.id, agent=f.agent, severity=f.severity, title=f.title,
                           summary=f.summary, recommendation=f.recommendation, node_id=f.node_id))
    a.scores = scores
    db.commit()
    return a, token


def intruder_token(db):
    from app.auth import create_access_token
    from app.models import Profile
    p = Profile(id=str(uuid.uuid4()), email="intruder@evil.com", full_name="Intruder")
    db.add(p)
    db.commit()
    return create_access_token(p.id, p.email)


def answer_until_done(client, aid, token, session, text="yes, multi-az"):
    while session["status"] == "waiting_user":
        q = next(q for q in session["questions"] if not q["answered"])
        r = client.post(f"/api/analyses/{aid}/a2a/{session['id']}/answer",
                        json={"question_id": q["id"], "answer": text}, headers=hdr(token))
        assert r.status_code == 200, r.text
        session = r.json()
    return session


class TestRun:
    def test_run_shape_and_pause(self, client, analysis):
        a, token = analysis
        r = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token))
        assert r.status_code == 200, r.text
        s = r.json()
        assert set(s) == {"id", "analysis_id", "status", "rounds", "messages", "questions", "verdict",
                          "score_deltas", "base_scores", "final_scores", "created_at"}
        assert s["analysis_id"] == a.id and s["rounds"] == 3
        assert s["status"] == "waiting_user" and s["verdict"] is None
        assert set(s["base_scores"]) == set(AGENT_KEYS)
        m = s["messages"][0]
        assert set(m) == {"id", "seq", "round", "sender", "recipient", "type", "content",
                          "node_ids", "score_delta", "created_at"}
        q = s["questions"][0]
        assert set(q) == {"id", "agent", "question", "node_ids", "answered", "answer"}
        assert q["answered"] is False and q["answer"] is None

    def test_full_flow_complete(self, client, analysis):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={"rounds": 3, "topic": "HA vs cost"},
                        headers=hdr(token)).json()
        s = answer_until_done(client, a.id, token, s)
        assert s["status"] == "complete"
        assert len({m["type"] for m in s["messages"]}) >= 3
        valid = {n["id"] for n in a.diagram_nodes}
        assert all(set(m["node_ids"]) <= valid for m in s["messages"])
        assert s["verdict"]["summary"] and "HA vs cost" in s["verdict"]["summary"]
        assert 0 <= s["verdict"]["final_score"] <= 100
        assert s["verdict"]["tensions"][0]["between"] == ["security", "cost"]
        assert len(s["questions"]) == 3 and all(q["answered"] for q in s["questions"])
        for k in AGENT_KEYS:
            assert s["final_scores"][k] == max(0, min(100, s["base_scores"][k] + s["score_deltas"][k]))

    def test_latest(self, client, analysis):
        a, token = analysis
        assert client.get(f"/api/analyses/{a.id}/a2a/latest", headers=hdr(token)).json() is None
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={"rounds": 1}, headers=hdr(token)).json()
        latest = client.get(f"/api/analyses/{a.id}/a2a/latest", headers=hdr(token)).json()
        assert latest["id"] == s["id"]
        assert [m["id"] for m in latest["messages"]] == [m["id"] for m in s["messages"]]

    def test_latest_missing_analysis_404(self, client, auth_user):
        _, token, _ = auth_user
        r = client.get(f"/api/analyses/{uuid.uuid4()}/a2a/latest", headers=hdr(token))
        assert r.status_code == 404

    @pytest.mark.parametrize("rounds", [0, 6, 99])
    def test_round_bound_enforced(self, client, analysis, rounds):
        a, token = analysis
        r = client.post(f"/api/analyses/{a.id}/a2a/run", json={"rounds": rounds}, headers=hdr(token))
        assert r.status_code == 422

    def test_max_rounds_respected(self, client, analysis):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={"rounds": 5}, headers=hdr(token)).json()
        s = answer_until_done(client, a.id, token, s)
        assert s["rounds"] == 5 and max(m["round"] for m in s["messages"]) <= 5

    def test_deterministic_across_sessions(self, client, analysis):
        a, token = analysis
        runs = []
        for _ in range(2):
            s = client.post(f"/api/analyses/{a.id}/a2a/run", json={"rounds": 3}, headers=hdr(token)).json()
            runs.append(s)
        strip = lambda s: [(m["seq"], m["round"], m["sender"], m["recipient"], m["type"], m["node_ids"],
                            m["score_delta"]) for m in s["messages"]]
        assert strip(runs[0]) == strip(runs[1])
        assert runs[0]["base_scores"] == runs[1]["base_scores"]


class TestA2C:
    def test_answer_resumes_and_is_stored(self, client, analysis):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token)).json()
        n = len(s["messages"])
        q = s["questions"][0]
        r = client.post(f"/api/analyses/{a.id}/a2a/{s['id']}/answer",
                        json={"question_id": q["id"], "answer": "No, single instance"}, headers=hdr(token))
        assert r.status_code == 200
        s2 = r.json()
        assert len(s2["messages"]) > n
        assert s2["messages"][n]["sender"] == "user" and s2["messages"][n]["type"] == "answer"
        assert s2["messages"][:n] == s["messages"]  # replay-free resume keeps earlier messages intact
        assert s2["questions"][0]["answered"] and s2["questions"][0]["answer"] == "No, single instance"

    def test_positive_answer_raises_asker_score(self, client, analysis):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token)).json()
        q = s["questions"][0]
        s = client.post(f"/api/analyses/{a.id}/a2a/{s['id']}/answer",
                        json={"question_id": q["id"], "answer": "yes, multi-az"}, headers=hdr(token)).json()
        assert s["score_deltas"][q["agent"]] > 0
        assert any(m["type"] == "revise_score" and m["sender"] == q["agent"] and m["score_delta"]
                   for m in s["messages"])

    def test_negative_answer_lowers(self, client, analysis):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token)).json()
        q = s["questions"][0]
        s = client.post(f"/api/analyses/{a.id}/a2a/{s['id']}/answer",
                        json={"question_id": q["id"], "answer": "no"}, headers=hdr(token)).json()
        assert s["score_deltas"][q["agent"]] < 0

    def test_question_cap_three(self, client, analysis):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={"rounds": 5}, headers=hdr(token)).json()
        s = answer_until_done(client, a.id, token, s, "yes")
        assert s["status"] == "complete"
        assert len(s["questions"]) == 3

    def test_double_answer_conflict(self, client, analysis):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token)).json()
        q = s["questions"][0]
        url = f"/api/analyses/{a.id}/a2a/{s['id']}/answer"
        assert client.post(url, json={"question_id": q["id"], "answer": "yes"}, headers=hdr(token)).status_code == 200
        assert client.post(url, json={"question_id": q["id"], "answer": "yes"}, headers=hdr(token)).status_code == 409

    def test_unknown_question_and_session(self, client, analysis):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token)).json()
        bad_q = client.post(f"/api/analyses/{a.id}/a2a/{s['id']}/answer",
                            json={"question_id": "nope", "answer": "x"}, headers=hdr(token))
        assert bad_q.status_code == 404
        bad_s = client.post(f"/api/analyses/{a.id}/a2a/{uuid.uuid4()}/answer",
                            json={"question_id": "nope", "answer": "x"}, headers=hdr(token))
        assert bad_s.status_code == 404
        empty = client.post(f"/api/analyses/{a.id}/a2a/{s['id']}/answer",
                            json={"question_id": s["questions"][0]["id"], "answer": ""}, headers=hdr(token))
        assert empty.status_code == 422

    def test_facts_reused_in_later_session(self, client, analysis):
        a, token = analysis
        s1 = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token)).json()
        s1 = answer_until_done(client, a.id, token, s1, "yes")
        answered_keys = {q["question"] for q in s1["questions"]}
        s2 = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token)).json()
        assert not ({q["question"] for q in s2["questions"]} & answered_keys)
        assert any("Reusing your earlier answer" in m["content"] for m in s2["messages"])


class TestReanalyze:
    def test_reruns_only_affected_agents(self, client, analysis):
        a, token = analysis
        nodes, edges = a.diagram_nodes, a.diagram_edges
        cache_id = next(n["id"] for n in nodes if n["data"]["label"] == "Redis")
        # Redis only touches Order Service in this graph: only agents whose findings reference
        # it or its neighbours should rerun, not the whole set.
        r = client.post(f"/api/analyses/{a.id}/reanalyze",
                        json={"nodes": nodes, "edges": edges, "changed_node_ids": [cache_id]},
                        headers=hdr(token))
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) == {"agents_rerun", "previous_scores", "scores", "findings"}
        assert 0 < len(body["agents_rerun"]) < len(AGENT_KEYS)
        for k in AGENT_KEYS:
            if k not in body["agents_rerun"]:
                assert body["scores"][k] == body["previous_scores"][k]
        assert set(body["previous_scores"]) == set(AGENT_KEYS)
        f = body["findings"][0]
        assert {"id", "agent", "severity", "title", "summary", "recommendation", "node_id"} <= set(f)

    def test_edit_changes_score_and_nothing_persisted(self, client, db, analysis):
        a, token = analysis
        nodes, edges = a.diagram_nodes, a.diagram_edges
        before = dict(a.scores)
        stored = db.query(Finding).filter(Finding.analysis_id == a.id).count()
        # remove the Worker (and its edges): reliability's DLQ finding disappears
        worker = next(n["id"] for n in nodes if n["data"]["label"] == "Worker")
        new_nodes = [n for n in nodes if n["id"] != worker]
        new_edges = [e for e in edges if worker not in (e["source"], e["target"])]
        r = client.post(f"/api/analyses/{a.id}/reanalyze",
                        json={"nodes": new_nodes, "edges": new_edges, "changed_node_ids": [worker]},
                        headers=hdr(token))
        body = r.json()
        assert "reliability" in body["agents_rerun"]
        assert body["scores"]["reliability"] > body["previous_scores"]["reliability"]
        assert body["previous_scores"] == before
        db.refresh(a)
        assert a.scores == before and len(a.diagram_nodes) == len(nodes)
        assert db.query(Finding).filter(Finding.analysis_id == a.id).count() == stored

    def test_no_changes_reruns_all(self, client, analysis):
        a, token = analysis
        r = client.post(f"/api/analyses/{a.id}/reanalyze",
                        json={"nodes": a.diagram_nodes, "edges": a.diagram_edges, "changed_node_ids": []},
                        headers=hdr(token))
        assert r.json()["agents_rerun"] == AGENT_KEYS

    def test_bad_node_rejected(self, client, analysis):
        a, token = analysis
        r = client.post(f"/api/analyses/{a.id}/reanalyze",
                        json={"nodes": [{"x": 1}], "edges": [], "changed_node_ids": []}, headers=hdr(token))
        assert r.status_code == 422

    @pytest.mark.parametrize("payload", [
        {"nodes": [{"id": "x", "data": None}], "edges": []},
        {"nodes": [{"id": "x", "data": "not-an-object"}], "edges": []},
        {"nodes": [], "edges": [{"source": "x", "target": "y", "data": None}]},
    ])
    def test_malformed_graph_rejected(self, client, analysis, payload):
        a, token = analysis
        r = client.post(f"/api/analyses/{a.id}/reanalyze", json=payload, headers=hdr(token))
        assert r.status_code == 422, r.text

    def test_work_endpoints_are_rate_limited(self, client, analysis, monkeypatch):
        a, token = analysis
        from app.limiter import limiter
        monkeypatch.setenv("A2A_WORK_RATE_LIMIT", "2/minute")
        monkeypatch.setattr(limiter, "enabled", True)
        limiter.reset()
        codes = [client.post(f"/api/analyses/{a.id}/a2a/run", json={},
                             headers=hdr(token)).status_code for _ in range(3)]
        assert 429 in codes


class TestAccess:
    @pytest.mark.parametrize("method,path,body", [
        ("POST", "/api/analyses/{id}/a2a/run", {}),
        ("GET", "/api/analyses/{id}/a2a/latest", None),
        ("POST", "/api/analyses/{id}/a2a/{sid}/answer", {"question_id": "x", "answer": "y"}),
        ("POST", "/api/analyses/{id}/reanalyze", {"nodes": [], "edges": [], "changed_node_ids": []}),
    ])
    def test_non_member_404(self, client, db, analysis, method, path, body):
        a, token = analysis
        s = client.post(f"/api/analyses/{a.id}/a2a/run", json={}, headers=hdr(token)).json()
        bad = intruder_token(db)
        url = path.replace("{id}", a.id).replace("{sid}", s["id"])
        r = client.request(method, url, json=body, headers=hdr(bad)) if body is not None \
            else client.request(method, url, headers=hdr(bad))
        assert r.status_code in (403, 404)
        assert r.status_code == 404

    def test_unauthenticated(self, client, analysis):
        a, _ = analysis
        assert client.post(f"/api/analyses/{a.id}/a2a/run", json={}).status_code in (401, 403)
        assert client.get(f"/api/analyses/{a.id}/a2a/latest").status_code in (401, 403)


class TestPrerequisites:
    def test_pipeline_steps_derive_from_agents(self):
        from app.services.pipeline import PIPELINE_STEPS
        agent_steps = [s for s in PIPELINE_STEPS if s.startswith("Running ")]
        assert agent_steps == [f"Running {AGENT_NAMES[k]}" for k in AGENT_KEYS]
        assert PIPELINE_STEPS[:3] == ["Parsing diagram", "Detecting components", "Building dependency graph"]
        assert PIPELINE_STEPS[-1] == "Generating final report"
        assert not any("DevOps" in s or "Database" in s for s in PIPELINE_STEPS)

    def test_debate_uses_real_agents(self):
        from app.services.debate import DEFAULT_DEBATE_AGENTS, run_debate
        assert set(DEFAULT_DEBATE_AGENTS) <= set(AGENT_KEYS)
        res = run_debate("Use Kafka?", [])
        assert [t["agent"] for t in res["debate_transcript"]] == [AGENT_NAMES[k] for k in DEFAULT_DEBATE_AGENTS]
        res = run_debate("Use Kafka?", [], ["observability", "performance", "bogus"])
        assert [t["agent"] for t in res["debate_transcript"]] == [AGENT_NAMES["observability"], AGENT_NAMES["performance"]]
        assert "DevOps" not in str(run_debate("x", []))

    def test_debate_endpoint_accepts_agents(self, client, analysis):
        a, token = analysis
        r = client.post(f"/api/analyses/{a.id}/debate", json={"topic": "t", "agents": ["cost", "security"]},
                        headers=hdr(token))
        assert r.status_code == 200
        assert len(r.json()["debate_transcript"]) == 2
        assert len(client.post(f"/api/analyses/{a.id}/debate", json={"topic": "t"},
                               headers=hdr(token)).json()["debate_transcript"]) == 4


def test_migration_applies_on_sqlite():
    """The 6a migration is dialect-agnostic: run it against a bare SQLite DB."""
    import importlib.util
    from pathlib import Path
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "6a_add_a2a_tables.py"
    spec = importlib.util.spec_from_file_location("mig6a", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE analyses (id CHAR(32) PRIMARY KEY)"))
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mod.upgrade()
            mod.upgrade()  # idempotent
        insp = sa.inspect(conn)
        for t in ("agent_sessions", "agent_messages", "agent_questions", "agent_facts"):
            assert insp.has_table(t)
        with Operations.context(ctx):
            mod.downgrade()
        assert not sa.inspect(conn).has_table("agent_sessions")
    assert mod.down_revision == "5b_fix_audit_logs_metadata"
