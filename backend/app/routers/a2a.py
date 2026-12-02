"""A2A (agent-to-agent) sessions, A2C questions and incremental re-analysis.

Same auth / ownership rules as the other analysis routes: callers must be a
member of the analysis' workspace, otherwise the analysis looks missing (404).
"""

import os
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.limiter import limiter
from app.models import (
    Analysis, AgentFact, AgentMessage, AgentQuestion, AgentSession, Finding, Profile, utcnow,
)
from app.routers.analyses import _user_can_access
from app.schemas import (
    A2AAnswerRequest, A2AMessageOut, A2AQuestionOut, A2ARunRequest, A2ASessionOut,
    A2AVerdictOut, FindingOut, ReanalyzeRequest, ReanalyzeResponse,
)
from app.services.a2a import Engine, final_scores, new_state
from app.services.agents import AGENT_KEYS, run_single_agent
from app.services.knowledge_graph import get_node_neighbors

from app.services.llm_context import request_scope_dependency

router = APIRouter(prefix="/api/analyses", tags=["a2a"],
                   dependencies=[Depends(request_scope_dependency())])

_ENGINE_FIELDS_NOT_IN_STATE_JSON = ("messages", "questions")


def _work_limit() -> str:
    """Rate limit for work-heavy A2A endpoints (each call can trigger LLM requests)."""
    return os.environ.get("A2A_WORK_RATE_LIMIT", "20/minute")


def _get_analysis(db: Session, user: Profile, analysis_id: str) -> Analysis:
    a = db.get(Analysis, analysis_id)
    if not a or a.deleted_at is not None or not _user_can_access(db, user.id, a):
        raise HTTPException(status_code=404, detail="Analysis not found")
    return a


def _to_out(s: AgentSession) -> A2ASessionOut:
    st = s.state or {}
    verdict = A2AVerdictOut(**s.verdict) if s.verdict else None
    return A2ASessionOut(
        id=s.id,
        analysis_id=s.analysis_id,
        status=s.status,
        rounds=s.rounds,
        messages=[A2AMessageOut(
            id=m.id, seq=m.seq, round=m.round, sender=m.sender, recipient=m.recipient, type=m.type,
            content=m.content, node_ids=m.node_ids or [], score_delta=m.score_delta,
            created_at=m.created_at,
        ) for m in s.messages],
        questions=[A2AQuestionOut(
            id=q.id, agent=q.agent, question=q.question, node_ids=q.node_ids or [],
            answered=bool(q.answered), answer=q.answer,
        ) for q in s.questions],
        verdict=verdict,
        score_deltas={k: int(v) for k, v in (s.score_deltas or st.get("deltas") or {}).items()},
        base_scores={k: int(v) for k, v in (s.base_scores or {}).items()},
        final_scores={k: int(v) for k, v in (s.final_scores or {}).items()},
        created_at=s.created_at,
    )


def _persist(db: Session, s: AgentSession, state: dict) -> None:
    """Write engine state back: new messages/questions as rows, the rest as JSON."""
    have = {m.seq for m in s.messages}
    for m in state["messages"]:
        if m["seq"] not in have:
            db.add(AgentMessage(
                id=m["id"], session_id=s.id, seq=m["seq"], round=m["round"], sender=m["sender"],
                recipient=m["recipient"], type=m["type"], content=m["content"],
                node_ids=m["node_ids"], score_delta=m["score_delta"], created_at=utcnow(),
            ))
    rows = {q.id: q for q in s.questions}
    for q in state["questions"]:
        row = rows.get(q["id"])
        if row is None:
            db.add(AgentQuestion(
                id=q["id"], session_id=s.id, seq=q["seq"], key=q["key"], agent=q["agent"],
                question=q["question"], node_ids=q["node_ids"], answered=q["answered"], answer=q["answer"],
            ))
        elif q["answered"] and not row.answered:
            row.answered, row.answer, row.answered_at = True, q["answer"], utcnow()
    s.status = state["status"]
    s.rounds = state["rounds"]
    s.score_deltas = dict(state["deltas"])
    s.final_scores = final_scores(state)
    s.verdict = state["verdict"]
    s.state = {k: v for k, v in state.items() if k not in _ENGINE_FIELDS_NOT_IN_STATE_JSON}
    db.commit()
    db.refresh(s)


def _load_state(s: AgentSession) -> dict:
    state = dict(s.state or {})
    state["messages"] = [{
        "id": m.id, "seq": m.seq, "round": m.round, "sender": m.sender, "recipient": m.recipient,
        "type": m.type, "content": m.content, "node_ids": list(m.node_ids or []),
        "score_delta": m.score_delta,
    } for m in s.messages]
    state["questions"] = [{
        "id": q.id, "key": q.key, "agent": q.agent, "question": q.question,
        "node_ids": list(q.node_ids or []), "answered": bool(q.answered), "answer": q.answer, "seq": q.seq,
    } for q in s.questions]
    return state


def _fact_rows(db: Session, analysis_id: str) -> list[dict]:
    return [{
        "key": f.key, "agent": f.agent, "question": f.question, "answer": f.answer,
        "node_ids": list(f.node_ids or []), "sentiment": f.sentiment,
    } for f in db.query(AgentFact).filter(AgentFact.analysis_id == analysis_id).order_by(AgentFact.key).all()]


@router.post("/{analysis_id}/a2a/run", response_model=A2ASessionOut)
@limiter.limit(_work_limit)
def run_a2a_session(
    request: Request,
    analysis_id: str,
    body: A2ARunRequest,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    a = _get_analysis(db, user, analysis_id)
    nodes, edges = a.diagram_nodes or [], a.diagram_edges or []
    if not nodes:
        raise HTTPException(status_code=409, detail="Analysis has no diagram to discuss yet")

    s = AgentSession(analysis_id=a.id, user_id=user.id, status="running",
                     rounds=body.rounds or 3, topic=body.topic, state={})
    db.add(s)
    db.flush()
    state = new_state(s.id, nodes, edges, body.rounds, body.topic, _fact_rows(db, a.id))
    s.base_scores = dict(state["base_scores"])
    s.rounds = state["rounds"]
    Engine(state, nodes, edges).advance()
    _persist(db, s, state)
    return _to_out(s)


@router.get("/{analysis_id}/a2a/latest", response_model=A2ASessionOut | None)
def get_latest_a2a_session(
    analysis_id: str,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    a = _get_analysis(db, user, analysis_id)
    s = (db.query(AgentSession).filter(AgentSession.analysis_id == a.id)
         .order_by(AgentSession.created_at.desc()).first())
    return _to_out(s) if s else None


@router.post("/{analysis_id}/a2a/{session_id}/answer", response_model=A2ASessionOut)
@limiter.limit(_work_limit)
def answer_a2a_question(
    request: Request,
    analysis_id: str,
    session_id: str,
    body: A2AAnswerRequest,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    a = _get_analysis(db, user, analysis_id)
    s = db.get(AgentSession, session_id)
    if not s or s.analysis_id != a.id:
        raise HTTPException(status_code=404, detail="Session not found")
    q = next((q for q in s.questions if q.id == body.question_id), None)
    if q is None:
        raise HTTPException(status_code=404, detail="Question not found")
    if q.answered:
        raise HTTPException(status_code=409, detail="Question already answered")
    if s.status != "waiting_user":
        raise HTTPException(status_code=409, detail="Session is not waiting for an answer")

    state = _load_state(s)
    eng = Engine(state, a.diagram_nodes or [], a.diagram_edges or [])
    eng.answer(body.question_id, body.answer)

    fact = state["facts"][q.key]
    existing = (db.query(AgentFact)
                .filter(AgentFact.analysis_id == a.id, AgentFact.key == q.key).first())
    if existing:
        existing.answer, existing.sentiment, existing.session_id = fact["answer"], fact["sentiment"], s.id
    else:
        db.add(AgentFact(analysis_id=a.id, session_id=s.id, key=q.key, agent=q.agent,
                         question=q.question, answer=fact["answer"], node_ids=list(q.node_ids or []),
                         sentiment=fact["sentiment"]))
    _persist(db, s, state)
    return _to_out(s)


# ── Incremental re-analysis ──

def _validate_graph(nodes: list[dict], edges: list[dict]) -> None:
    """Reject graph shapes the agent parsers cannot handle (422, not 500)."""
    for n in nodes:
        if not isinstance(n, dict) or not isinstance(n.get("id"), str):
            raise HTTPException(status_code=422, detail="Every node needs a string 'id'")
        if "data" in n and not isinstance(n["data"], dict):
            raise HTTPException(status_code=422, detail="Node data must be an object")
    for e in edges:
        if not isinstance(e, dict):
            raise HTTPException(status_code=422, detail="Every edge must be an object")
        if "data" in e and not isinstance(e["data"], dict):
            raise HTTPException(status_code=422, detail="Edge data must be an object")


def _affected_agents(
    stored: list[Finding], old_nodes: list[dict], old_edges: list[dict],
    nodes: list[dict], edges: list[dict], changed: list[str],
) -> list[str]:
    """Agents whose findings touch a changed node or one of its graph neighbours.

    Falls back to every agent when nothing was changed or nothing can be matched.
    """
    if not changed:
        return list(AGENT_KEYS)
    touched = set(changed)
    for ns, es in ((old_nodes, old_edges), (nodes, edges)):
        for nid in changed:
            if any(n.get("id") == nid for n in ns):
                nb = get_node_neighbors(ns, es, nid)
                touched.update(x["id"] for x in nb["upstream"] + nb["downstream"])
    live_ids = {n.get("id") for n in nodes}
    hit: set[str] = set()
    for f in stored:
        if f.node_id and (f.node_id in touched or f.node_id not in live_ids):
            hit.add(f.agent)
    if not hit:
        return list(AGENT_KEYS)
    return [k for k in AGENT_KEYS if k in hit]


@router.post("/{analysis_id}/reanalyze", response_model=ReanalyzeResponse)
@limiter.limit(_work_limit)
def reanalyze(
    request: Request,
    analysis_id: str,
    body: ReanalyzeRequest,
    user: Annotated[Profile, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Re-run only the agents affected by an edit and return a before/after diff.

    The repo has no real version store (``/versions`` is synthesised from the
    analysis row), so the stored analysis is left untouched.
    """
    a = _get_analysis(db, user, analysis_id)
    _validate_graph(body.nodes, body.edges)

    stored = [f for f in a.findings if f.deleted_at is None]
    rerun = _affected_agents(stored, a.diagram_nodes or [], a.diagram_edges or [],
                             body.nodes, body.edges, body.changed_node_ids)
    previous = {k: int((a.scores or {}).get(k, 0)) for k in AGENT_KEYS}
    scores = dict(previous)
    findings: list[FindingOut] = [
        FindingOut(id=f.id, agent=f.agent, severity=f.severity, title=f.title, summary=f.summary,
                   recommendation=f.recommendation, node_id=f.node_id)
        for f in stored if f.agent not in rerun
    ]
    for key in rerun:
        new_findings, score = run_single_agent(key, body.nodes, body.edges)
        scores[key] = int(score)
        findings.extend(
            FindingOut(id=f"reanalysis-{key}-{i}", agent=f.agent, severity=f.severity, title=f.title,
                       summary=f.summary, recommendation=f.recommendation, node_id=f.node_id)
            for i, f in enumerate(new_findings)
        )
    return ReanalyzeResponse(agents_rerun=rerun, previous_scores=previous, scores=scores, findings=findings)
