"""Agent-to-agent (A2A) message bus with agent-to-client (A2C) questions.

Each of the seven analysis agents is its own participant with its own findings
and score (``run_single_agent``). They talk over a bounded number of rounds
using typed messages that reference real node ids; they can call knowledge-graph
tools (neighbors / dependencies / impact) to ground those messages. A mediator
closes the session with a verdict that cites message ids.

Two engines share one state machine:

* heuristic (default, no LLM configured): fully deterministic and graph-grounded;
* LLM (any provider configured): one ``llm_complete`` call per agent turn with a
  per-agent system prompt, conversation memory, strict JSON parsing and a
  per-step fallback to the heuristic message when the model misbehaves.

The run is a resumable state machine. When an agent lacks evidence it emits a
``question`` addressed to the user and the session pauses (status
``waiting_user``); ``Engine.answer`` stores the answer as a fact and resumes.

All state lives in a plain JSON-serialisable dict (see ``new_state``) so the
router can persist it on ``AgentSession`` and rebuild the engine later.
"""

from __future__ import annotations

import hashlib
from typing import Any

from app.services.agents import AGENT_KEYS, AGENT_NAMES, run_single_agent
from app.services.knowledge_graph import (
    compute_impact_matrix,
    get_node_dependencies,
    get_node_neighbors,
)
from app.services.diagram import node_labels
from app.services.llm import _extract_json, configured_providers, llm_complete

MESSAGE_TYPES = (
    "claim", "challenge", "support", "request_evidence", "revise_score",
    "concede", "question", "answer", "verdict",
)
DEFAULT_ROUNDS = 3
MAX_ROUNDS = 5
MAX_QUESTIONS = 3
MAX_MESSAGE_DELTA = 8        # per revise_score-style message
MAX_AGENT_DELTA = 15         # cumulative per agent across the session
LLM_CALL_BUDGET = 80         # hard cap on llm_complete calls per session
LLM_TOOL_CALLS_PER_STEP = 2
LLM_PROMPT_CHAR_BUDGET = 7000

_SEV_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
_ROUND3_ORDER = [
    "cost", "reliability", "observability", "performance",
    "maintainability", "scalability", "security",
]
_RECIPIENTS = set(AGENT_KEYS) | {"all", "user"}

_STATEFUL_KW = ("postgres", "database", "db", "mysql", "sql", "mongo", "dynamo", "rds")
_CACHE_KW = ("redis", "cache", "memcache")
_GATEWAY_KW = ("gateway", "api", "load balancer", "lb", "ingress")


def clamp_rounds(rounds: int | None) -> int:
    if rounds is None:
        return DEFAULT_ROUNDS
    try:
        return max(1, min(MAX_ROUNDS, int(rounds)))
    except (TypeError, ValueError):
        return DEFAULT_ROUNDS


# --------------------------------------------------------------------------
# Graph tools (thin, grounded wrappers over knowledge_graph.py)
# --------------------------------------------------------------------------

class GraphTools:
    def __init__(self, nodes: list[dict], edges: list[dict]):
        self.nodes = nodes or []
        self.edges = edges or []
        self.labels = node_labels(self.nodes)
        self.ids = set(self.labels)
        self._impact = {e["node_id"]: e for e in compute_impact_matrix(self.nodes, self.edges)}

    def label(self, node_id: str | None) -> str:
        return self.labels.get(node_id or "", node_id or "?")

    def valid(self, ids: Any) -> list[str]:
        out: list[str] = []
        for i in ids or []:
            if isinstance(i, str) and i in self.ids and i not in out:
                out.append(i)
        return out

    def find(self, *keywords: str) -> str | None:
        for nid, label in self.labels.items():
            low = label.lower()
            if any(kw in low for kw in keywords):
                return nid
        return None

    def top_impact(self) -> str | None:
        ranked = sorted(self._impact.values(), key=lambda e: (-e["impact_score"], e["node_id"]))
        return ranked[0]["node_id"] if ranked else None

    # -- tools exposed to agents --
    def neighbors(self, node_id: str) -> dict:
        return get_node_neighbors(self.nodes, self.edges, node_id)

    def dependencies(self, node_id: str) -> dict:
        return get_node_dependencies(self.nodes, self.edges, node_id)

    def impact(self, node_id: str) -> dict:
        """Blast radius if ``node_id`` fails: every client that transitively calls it."""
        entry = self._impact.get(node_id)
        if not entry:
            return {"node_id": node_id, "label": self.label(node_id), "affected_count": 0,
                    "dependents": [], "impact_pct": 0}
        deps = self.dependencies(node_id)
        dependents = sorted(d["label"] for d in deps["upstream_dependencies"])
        return {
            "node_id": node_id,
            "label": entry["label"],
            "affected_count": entry["affected_count"],
            "dependents": dependents,
            "impact_pct": entry["impact_score"],
            "degree": entry["degree_centrality"],
        }

    def call(self, tool: str, node_id: str) -> dict | None:
        if node_id not in self.ids:
            return None
        fn = {"neighbors": self.neighbors, "dependencies": self.dependencies, "impact": self.impact}.get(tool)
        return fn(node_id) if fn else None

    def adjacent(self, a: str, b: str) -> bool:
        return any(
            {e.get("source"), e.get("target")} == {a, b} for e in self.edges
        )


# --------------------------------------------------------------------------
# Sentiment of free-text user answers
# --------------------------------------------------------------------------

_POS = ("yes", "yep", "yeah", "true", "multi-az", "multi az", "multiaz", "enabled", "clustered",
        "encrypted", "replica", "replicated", "tls", "https", "failover", "deployed", "configured", "ha ")
_NEG = ("no", "not", "none", "nope", "false", "single", "disabled", "unencrypted", "plain", "never",
        "don't", "dont", "isn't", "without")


def answer_sentiment(text: str) -> int:
    """+1 mitigated / good, -1 risk confirmed, 0 unclear."""
    low = (text or "").strip().lower()
    if not low:
        return 0
    first = low.replace(",", " ").replace(".", " ").split()[0] if low.split() else ""
    if first in ("no", "nope", "not", "none", "never"):
        return -1
    if first in ("yes", "yep", "yeah", "y", "true"):
        return 1
    padded = f" {low} "
    pos = sum(1 for w in _POS if w in padded)
    neg = sum(1 for w in _NEG if f" {w} " in padded)
    return 1 if pos > neg else -1 if neg > pos else 0


_SENTIMENT_DELTA = {1: 5, 0: 0, -1: -4}


# --------------------------------------------------------------------------
# Per-agent system prompts for the LLM path
# --------------------------------------------------------------------------

_AGENT_ROLE = {
    "scalability": "horizontal scaling, bottlenecks and capacity headroom",
    "security": "authn/z, network exposure, secrets and threat surface",
    "reliability": "failure modes, redundancy, blast radius and recovery",
    "performance": "latency, caching, query patterns and hot paths",
    "cost": "infrastructure spend, idle waste and right-sizing (you tend to propose savings)",
    "maintainability": "modularity, coupling, ownership and developer ergonomics",
    "observability": "logs, metrics, traces and alert coverage",
}

_PROTOCOL = (
    "You are one participant in a bounded multi-agent architecture review. Other agents and the user "
    "can read what you write. Reference real node ids only. Be concrete and brief (max 3 sentences).\n"
    "Message types: claim, challenge, support, request_evidence, revise_score, concede, question, answer.\n"
    "Use type 'question' with recipient 'user' ONLY when the graph lacks evidence you need.\n"
    "To look something up first, reply with ONLY {\"tool\": \"neighbors|dependencies|impact\", \"node_id\": \"...\"}.\n"
    "Otherwise reply with ONLY JSON: {\"type\": ..., \"recipient\": <agent key|all|user>, \"content\": ..., "
    "\"node_ids\": [...], \"score_delta\": integer between -8 and 8 (revise_score/concede only, else 0)}."
)


def _system_prompt(agent: str) -> str:
    return (f"You are the {AGENT_NAMES[agent]}, a specialist in {_AGENT_ROLE[agent]}.\n" + _PROTOCOL)


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------

def new_state(
    session_id: str,
    nodes: list[dict],
    edges: list[dict],
    rounds: int | None = None,
    topic: str | None = None,
    facts: list[dict] | None = None,
    use_llm: bool | None = None,
) -> dict:
    """Build the initial state: run every agent once for findings + base scores."""
    findings: dict[str, list[dict]] = {}
    base: dict[str, int] = {}
    for key in AGENT_KEYS:
        f, score = run_single_agent(key, nodes, edges)
        findings[key] = sorted(
            (x.to_dict() for x in f),
            key=lambda d: (_SEV_RANK.get(d["severity"], 9), d["title"]),
        )
        base[key] = int(score)
    llm = bool(configured_providers()) if use_llm is None else bool(use_llm)
    return {
        "session_id": session_id,
        "rounds": clamp_rounds(rounds),
        "topic": topic,
        "llm": llm,
        "llm_calls": 0,
        "status": "running",
        "cursor": 0,
        "base_scores": base,
        "deltas": {k: 0 for k in AGENT_KEYS},
        "findings": findings,
        "messages": [],
        "questions": [],
        "facts": {f["key"]: dict(f) for f in (facts or [])},
        "asked": 0,
        "considered": [],
        "tensions": [],
        "proposal": None,
        "verdict": None,
        "pending_q": None,
    }


def final_scores(state: dict) -> dict[str, int]:
    return {
        k: max(0, min(100, state["base_scores"][k] + state["deltas"].get(k, 0)))
        for k in AGENT_KEYS
    }


def plan(rounds: int) -> list[tuple[int, str]]:
    steps: list[tuple[int, str]] = []
    for r in range(1, clamp_rounds(rounds) + 1):
        order = _ROUND3_ORDER if r == 3 else AGENT_KEYS
        steps.extend((r, a) for a in order)
    return steps


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------

class Engine:
    def __init__(self, state: dict, nodes: list[dict], edges: list[dict]):
        self.st = state
        self.g = GraphTools(nodes, edges)
        self.sid12 = str(state["session_id"]).replace("-", "")[:12]

    # -- public --------------------------------------------------------
    def advance(self) -> dict:
        st = self.st
        if st["status"] != "running":
            return st
        steps = plan(st["rounds"])
        while st["cursor"] < len(steps):
            rnd, agent = steps[st["cursor"]]
            st["cursor"] += 1
            self._step(rnd, agent)
            if st["status"] == "waiting_user":
                return st
        self._finish()
        return st

    def answer(self, question_id: str, text: str) -> dict:
        """Store the user's answer as a fact, let the asking agent react, resume."""
        st = self.st
        q = next((x for x in st["questions"] if x["id"] == question_id), None)
        if q is None or q["answered"]:
            raise KeyError(question_id)
        text = text.strip()
        sentiment = answer_sentiment(text)
        q["answered"], q["answer"] = True, text
        st["facts"][q["key"]] = {
            "key": q["key"], "agent": q["agent"], "question": q["question"],
            "answer": text, "node_ids": list(q["node_ids"]), "sentiment": sentiment,
        }
        rnd = self._current_round()
        self._emit("user", q["agent"], "answer", text, q["node_ids"], rnd)
        label = self.g.label(q["node_ids"][0]) if q["node_ids"] else "this component"
        reaction = {
            1: f"Thanks. That mitigates my concern about {label}; raising my score.",
            0: f"Thanks, but the answer about {label} does not settle it; keeping my score.",
            -1: f"Thanks. That confirms the risk around {label}; lowering my score.",
        }[sentiment]
        self._emit(q["agent"], "all", "revise_score", reaction, q["node_ids"], rnd,
                   {q["agent"]: _SENTIMENT_DELTA[sentiment]})
        st["pending_q"] = None
        st["status"] = "running"
        return self.advance()

    # -- emission ------------------------------------------------------
    def _current_round(self) -> int:
        return self.st["messages"][-1]["round"] if self.st["messages"] else 1

    def _emit(self, sender: str, recipient: str, mtype: str, content: str,
              node_ids: list[str] | None, rnd: int, delta: dict[str, int] | None = None) -> dict:
        st = self.st
        if mtype not in MESSAGE_TYPES:
            mtype = "claim"
        if recipient not in _RECIPIENTS:
            recipient = "all"
        applied: dict[str, int] = {}
        for agent, d in (delta or {}).items():
            if agent not in AGENT_KEYS:
                continue
            d = max(-MAX_MESSAGE_DELTA, min(MAX_MESSAGE_DELTA, int(d)))
            cur = st["deltas"].get(agent, 0)
            new = max(-MAX_AGENT_DELTA, min(MAX_AGENT_DELTA, cur + d))
            if new != cur:
                st["deltas"][agent] = new
                applied[agent] = new - cur
        seq = len(st["messages"]) + 1
        msg = {
            "id": f"{self.sid12}-m{seq}",
            "seq": seq,
            "round": rnd,
            "sender": sender,
            "recipient": recipient,
            "type": mtype,
            "content": content.strip(),
            "node_ids": self.g.valid(node_ids),
            "score_delta": applied or None,
        }
        st["messages"].append(msg)
        return msg

    def _top(self, agent: str) -> dict | None:
        return self.st["findings"][agent][0] if self.st["findings"][agent] else None

    def _msgs(self, **match: Any) -> list[dict]:
        return [m for m in self.st["messages"] if all(m.get(k) == v for k, v in match.items())]

    def _tension(self, challenger: str, target: str) -> dict | None:
        return next((t for t in self.st["tensions"]
                     if t["between"] == [challenger, target]), None)

    def _fact_sentiment(self, node_id: str | None) -> int | None:
        """Sentiment of the strongest known fact about a node (or None)."""
        if not node_id:
            return None
        found = [f["sentiment"] for f in self.st["facts"].values() if node_id in f.get("node_ids", [])]
        if not found:
            return None
        return min(found) if min(found) < 0 else max(found)

    # -- step dispatch -------------------------------------------------
    def _step(self, rnd: int, agent: str) -> None:
        if self.st["llm"] and self._llm_step(rnd, agent):
            return
        self._heuristic_step(rnd, agent)

    def _heuristic_step(self, rnd: int, agent: str) -> None:
        if rnd == 1:
            self._h_claim(agent)
        elif rnd == 2:
            self._h_react(agent, rnd)
        elif rnd == 3:
            self._h_resolve(agent, rnd)
        else:
            self._h_followup(agent, rnd)
        # An agent may ask the user once, in round 2 (or round 1 for 1-round runs).
        if rnd == min(2, self.st["rounds"]) and self.st["status"] == "running":
            self._maybe_ask(agent, rnd)

    # -- heuristic: round 1 --------------------------------------------
    def _proposal_node(self) -> str | None:
        return (self.g.find(*_STATEFUL_KW) or self.g.find(*_CACHE_KW) or self.g.top_impact())

    def _h_claim(self, agent: str) -> None:
        st, g = self.st, self.g
        f = self._top(agent)
        score = st["base_scores"][agent]
        if f:
            text = (f"{f['severity'].upper()}: {f['title']}. {f['summary']} "
                    f"Recommendation: {f['recommendation']} (my {agent} score: {score}/100)")
            nodes = [f["node_id"]] if f.get("node_id") else []
        else:
            text = f"No material {agent} concerns found in this diagram (my score: {score}/100)."
            nodes = []
        if agent == "cost":
            node = self._proposal_node()
            if node:
                st["proposal"] = node
                text += (f" To cut spend I propose running {g.label(node)} as a single instance "
                         f"in one availability zone (roughly 30-45% cheaper for that tier).")
                nodes = [node] + [n for n in nodes if n != node]
        self._emit(agent, "all", "claim", text, nodes, 1)

    # -- heuristic: round 2 --------------------------------------------
    def _h_react(self, agent: str, rnd: int) -> None:
        st, g = self.st, self.g
        proposal = st["proposal"]
        cost_claim = next(iter(self._msgs(sender="cost", type="claim")), None)

        if agent == "security" and proposal and cost_claim:
            info = g.impact(proposal)
            dep = ", ".join(info["dependents"][:3]) or "no upstream components"
            msg = self._emit(
                agent, "cost", "challenge",
                f"Challenging {cost_claim['id']}: a lone {g.label(proposal)} removes segmentation and a patch/rotation "
                f"window without downtime; {info['affected_count'] - 1} upstream component(s) ({dep}) share its fate "
                f"and its credentials.", [proposal], rnd)
            st["tensions"].append({
                "between": ["security", "cost"], "topic": f"Single-instance {g.label(proposal)}",
                "node_id": proposal, "status": "open", "resolution": None,
                "challenge_msg": msg["id"], "delta": 0, "revised": [],
            })
            return

        if agent == "reliability" and proposal and cost_claim:
            info = g.impact(proposal)
            chal = next(iter(self._msgs(sender="security", type="challenge")), None)
            dep = ", ".join(info["dependents"][:4]) or "none"
            self._emit(
                agent, "security", "support",
                f"Supporting {chal['id'] if chal else 'the challenge'} with graph evidence: failure of "
                f"{g.label(proposal)} takes down {info['affected_count']} of {len(g.ids)} components "
                f"({info['impact_pct']}% blast radius; dependents: {dep}) and there is no standby shown.",
                [proposal], rnd)
            return

        if agent == "cost":
            rel = self._top("reliability")
            if rel and rel.get("node_id") in g.ids:
                n = rel["node_id"]
                self._emit(
                    agent, "reliability", "request_evidence",
                    f"Before I accept the standby cost for {g.label(n)} ('{rel['title']}'): quantify the downtime "
                    f"cost and RTO target. Doubling that tier is only justified if the blast radius is large.",
                    [n], rnd)
                return

        self._overlap_or_evidence(agent, rnd)

    def _overlap_or_evidence(self, agent: str, rnd: int) -> None:
        g = self.g
        mine = self._top(agent)
        mine_nodes: set[str] = set()
        if mine and mine.get("node_id") in g.ids:
            mine_nodes.add(mine["node_id"])
        near = set(mine_nodes)
        for n in mine_nodes:
            nb = g.neighbors(n)
            near.update(x["id"] for x in nb["upstream"] + nb["downstream"])

        others = [k for k in AGENT_KEYS if k != agent and k != "cost"]
        for other in others:
            f = self._top(other)
            if not f or f.get("node_id") not in g.ids:
                continue
            node = f["node_id"]
            if near and node in near:
                nb = g.neighbors(node)
                anchor = (sorted(mine_nodes)[0] if mine_nodes else node)
                rel = "the same component" if node in mine_nodes else f"adjacent to {g.label(anchor)}"
                self._emit(
                    agent, other, "support",
                    f"Supporting {other}'s '{f['title']}': {g.label(node)} is {rel} "
                    f"({len(nb['upstream'])} upstream, {len(nb['downstream'])} downstream links), "
                    f"which compounds my own concern" + (f" '{mine['title']}'." if mine else "."),
                    [node] + ([anchor] if anchor != node else []), rnd)
                return

        ranked = sorted(
            (k for k in others if self._top(k) and self._top(k).get("node_id") in g.ids),
            key=lambda k: (_SEV_RANK.get(self._top(k)["severity"], 9), AGENT_KEYS.index(k)),
        )
        if ranked:
            target = ranked[0]
            f = self._top(target)
            info = g.impact(f["node_id"])
            self._emit(
                agent, target, "request_evidence",
                f"Which paths does '{f['title']}' actually affect? The graph shows {info['affected_count'] - 1} "
                f"upstream dependent(s) of {g.label(f['node_id'])}; what evidence supports the severity?",
                [f["node_id"]], rnd)

    # -- heuristic: round 3 --------------------------------------------
    def _h_resolve(self, agent: str, rnd: int) -> None:
        st, g = self.st, self.g

        if agent == "cost":
            for t in st["tensions"]:
                if t["between"][1] != "cost" or t["status"] != "open":
                    continue
                node = t["node_id"]
                info = g.impact(node)
                upstream = max(0, info["affected_count"] - 1)
                fs = self._fact_sentiment(node)
                concede = (upstream >= 2 and fs != -1) or fs == 1
                if concede:
                    why = (f"your confirmation that {g.label(node)} is already highly available"
                           if fs == 1 else f"{upstream} dependent components would go down with it")
                    msg = self._emit(
                        "cost", t["between"][0], "concede",
                        f"Conceding {t['challenge_msg']}: I withdraw the single-instance proposal for "
                        f"{g.label(node)} because of {why}; my savings estimate was too optimistic.",
                        [node], rnd, {"cost": -2})
                    t["status"], t["delta"] = "conceded", -(2 + min(3, upstream))
                    t["resolution"] = (f"cost withdrew the single-instance proposal for {g.label(node)} "
                                       f"({why}); keep the replicated deployment [{t['challenge_msg']}, {msg['id']}]")
                else:
                    why = ("it is already single-instance per your answer, so the proposal is the status quo"
                           if fs == -1 else f"{g.label(node)} has no upstream dependents")
                    msg = self._emit(
                        "cost", t["between"][0], "answer",
                        f"Responding to {t['challenge_msg']}: I keep the proposal because {why}. "
                        f"Revisit when traffic or dependents grow.", [node], rnd)
                    t["status"] = "defended"
                    t["delta"] = 0 if fs == -1 else 2
                    t["resolution"] = (f"unresolved: cost keeps the single-instance proposal for {g.label(node)} "
                                       f"({why}); risk accepted for now [{t['challenge_msg']}, {msg['id']}]")
            # answer evidence requests aimed at cost (none by default) fall through
        # answer evidence requests addressed to this agent
        for req in [m for m in self._msgs(type="request_evidence", recipient=agent)]:
            if any(m["type"] == "answer" and m["sender"] == agent and m["recipient"] == req["sender"]
                   and m["round"] >= req["round"] and req["id"] in m["content"] for m in st["messages"]):
                continue
            node = req["node_ids"][0] if req["node_ids"] else None
            if not node:
                continue
            info = g.impact(node)
            dep = ", ".join(info["dependents"][:4]) or "none"
            self._emit(
                agent, req["sender"], "answer",
                f"Answering {req['id']}: failure of {g.label(node)} reaches {info['affected_count']} of "
                f"{len(g.ids)} components ({info['impact_pct']}%; dependents: {dep}). "
                f"That is the evidence behind my severity rating.", [node], rnd)

        # challengers revise after the target answered
        for t in st["tensions"]:
            if t["between"][0] == agent and t["status"] in ("conceded", "defended") and agent not in t["revised"]:
                node = t["node_id"]
                d = t["delta"]
                t["revised"].append(agent)
                if t["status"] == "conceded":
                    text = (f"Revising my score down by {abs(d)}: the graph shows the exposure around "
                            f"{g.label(node)} is wider than my first estimate.")
                else:
                    text = (f"Revising my score {'up by ' + str(d) if d > 0 else 'unchanged'}: "
                            f"{g.label(node)} has limited blast radius today.")
                self._emit(agent, "all", "revise_score", text, [node], rnd, {agent: d} if d else None)

        # supporters of a challenger follow its revision (half magnitude)
        for sup in self._msgs(sender=agent, type="support"):
            tens = next((t for t in st["tensions"]
                         if t["between"][0] == sup["recipient"] and t["status"] in ("conceded", "defended")), None)
            if tens and agent not in tens["revised"] and tens["delta"]:
                d = int(tens["delta"] / 2) or (1 if tens["delta"] > 0 else -1)
                tens["revised"].append(agent)
                self._emit(agent, "all", "revise_score",
                           f"Adjusting my score by {d:+d} in line with {sup['recipient']}'s revision "
                           f"on {g.label(tens['node_id'])}.", [tens["node_id"]], rnd, {agent: d})
            elif not tens and sup["recipient"] in AGENT_KEYS and sup["round"] == 2:
                f = self._top(sup["recipient"])
                if f and f["severity"] in ("critical", "high") and sup["id"] not in self._revised_support():
                    self._revised_support().append(sup["id"])
                    self._emit(agent, "all", "revise_score",
                               f"{sup['recipient']}'s '{f['title']}' compounds my own finding; lowering my score by 1.",
                               sup["node_ids"], rnd, {agent: -1})

    def _revised_support(self) -> list:
        return self.st.setdefault("revised_support", [])

    # -- heuristic: rounds 4-5 -----------------------------------------
    def _h_followup(self, agent: str, rnd: int) -> None:
        st, g = self.st, self.g
        open_t = [t for t in st["tensions"] if t["status"] == "defended"]
        if rnd == 4:
            for t in open_t:
                if t["between"][0] == agent:
                    self._emit(agent, t["between"][1], "question",
                               f"Follow-up on {t['challenge_msg']}: what compensating control (backups, restore "
                               f"time, patch window) covers a single {g.label(t['node_id'])}?",
                               [t["node_id"]], rnd)
                    t["asked"] = True
            if not open_t:
                self._top_node_support(agent, rnd)
        elif rnd == 5:
            for t in open_t:
                if t["between"][1] == agent and t.get("asked") and not t.get("answered"):
                    self._emit(agent, t["between"][0], "answer",
                               f"Compensating controls for {g.label(t['node_id'])}: automated snapshots and a "
                               f"documented restore runbook; I accept a recovery-time budget instead of a standby.",
                               [t["node_id"]], rnd)
                    t["answered"] = True
            for t in open_t:
                if t["between"][0] == agent and t.get("answered") and t["status"] == "defended":
                    msg = self._emit(agent, t["between"][1], "concede",
                                     f"Accepting the compensating controls for {g.label(t['node_id'])}; "
                                     f"downgrading the concern to monitored risk.", [t["node_id"]], rnd, {agent: 1})
                    t["status"] = "resolved"
                    t["resolution"] = (f"resolved: {t['between'][1]} documented compensating controls for "
                                       f"{g.label(t['node_id'])}; {agent} accepted [{t['challenge_msg']}, {msg['id']}]")

    def _top_node_support(self, agent: str, rnd: int) -> None:
        top = self.g.top_impact()
        f = self._top(agent)
        if not top or not f or f["severity"] not in ("critical", "high"):
            return
        node = f.get("node_id") if f.get("node_id") in self.g.ids else top
        deps = self.g.dependencies(node)
        chain = ", ".join(d["label"] for d in deps["upstream_dependencies"][:4]) or "no upstream callers"
        self._emit(agent, "all", "support",
                   f"Round {rnd} check on '{f['title']}': upstream chain of {self.g.label(node)} is {chain}; "
                   f"I stand by the recommendation.", [node], rnd)

    # -- A2C questions -------------------------------------------------
    def _candidate(self, agent: str) -> tuple[str, str, str] | None:
        """(key, question, node_id) when the graph lacks evidence for this agent."""
        g = self.g
        labels = [label.lower() for label in g.labels.values()]

        def has(*kw: str) -> bool:
            return any(any(k in label for k in kw) for label in labels)

        if agent == "reliability":
            n = g.find(*_STATEFUL_KW)
            if n and not has("replica", "failover", "multi", "standby"):
                return f"ha:{n}", f"Is {g.label(n)} deployed multi-AZ with automatic failover?", n
        elif agent == "scalability":
            n = g.find(*_CACHE_KW)
            if n and not has("cluster", "multi", "elasticache"):
                return f"cache:{n}", f"Is {g.label(n)} a clustered (multi-AZ) deployment rather than a single node?", n
        elif agent == "security":
            n = g.find(*_GATEWAY_KW) or g.top_impact()
            if n and not has("tls", "https", "waf"):
                return f"tls:{n}", f"Is traffic to {g.label(n)} encrypted with TLS and is it reachable from the public internet?", n
        elif agent == "performance":
            n = g.find(*_STATEFUL_KW)
            if n and not has("cache", "redis", "replica"):
                return f"readpath:{n}", f"Is there a read replica or caching layer in front of {g.label(n)} that the diagram omits?", n
        elif agent == "observability":
            n = g.find(*_GATEWAY_KW) or g.top_impact()
            if n and not has("monitor", "observ", "grafana", "prometheus", "datadog", "trace"):
                return f"obs:{n}", f"Is a metrics/tracing collector deployed outside this diagram that covers {g.label(n)}?", n
        elif agent == "cost":
            n = g.find("worker", "service", "server")
            if n and len(g.nodes) >= 5:
                return f"sizing:{n}", f"Is {g.label(n)} sized for peak load, or are reserved/committed-use discounts already in place?", n
        return None

    def _maybe_ask(self, agent: str, rnd: int) -> None:
        st = self.st
        cand = self._candidate(agent)
        if not cand:
            return
        key, text, node = cand
        if key in st["considered"]:
            return
        st["considered"].append(key)
        self._ask_or_reuse(agent, key, text, [node], rnd)

    def _ask_or_reuse(self, agent: str, key: str, text: str, nodes: list[str], rnd: int) -> bool:
        """Reuse a stored fact, or pause for the user. Returns True if the session paused."""
        st = self.st
        fact = st["facts"].get(key)
        if fact:
            self._emit(agent, "all", "revise_score",
                       f"Reusing your earlier answer ('{fact['answer']}') to '{fact['question']}'; "
                       f"adjusting my score accordingly.", nodes, rnd,
                       {agent: _SENTIMENT_DELTA[fact["sentiment"]]})
            return False
        if st["asked"] >= MAX_QUESTIONS:
            return False
        st["asked"] += 1
        msg = self._emit(agent, "user", "question", text, nodes, rnd)
        qid = f"{self.sid12}-q{len(st['questions']) + 1}"
        st["questions"].append({
            "id": qid, "key": key, "agent": agent, "question": text,
            "node_ids": list(msg["node_ids"]), "answered": False, "answer": None, "seq": msg["seq"],
        })
        st["pending_q"] = qid
        st["status"] = "waiting_user"
        return True

    # -- verdict -------------------------------------------------------
    def _finish(self) -> None:
        st = self.st
        verdict = self._llm_verdict() if st["llm"] else None
        if verdict is None:
            verdict = self._heuristic_verdict()
        st["verdict"] = verdict
        self._emit("mediator", "all", "verdict", verdict["summary"], [], st["rounds"])
        st["status"] = "complete"

    def _heuristic_verdict(self) -> dict:
        st, g = self.st, self.g
        fin = final_scores(st)
        base_avg = round(sum(st["base_scores"].values()) / len(AGENT_KEYS))
        final = round(sum(fin.values()) / len(AGENT_KEYS))
        msgs = st["messages"]
        movers = sorted(((k, st["deltas"][k]) for k in AGENT_KEYS if st["deltas"][k]),
                        key=lambda kv: (-abs(kv[1]), kv[0]))
        agreements: list[str] = []
        for t in st["tensions"]:
            if t["status"] in ("conceded", "resolved"):
                ids = [t["challenge_msg"]] + [m["id"] for m in msgs
                       if m["type"] in ("support", "concede") and t["node_id"] in m["node_ids"]]
                agreements.append(f"{t['topic']}: " + t["resolution"].split(" [")[0]
                                  + f" [{', '.join(dict.fromkeys(ids))}]")
        for m in msgs:
            if m["type"] == "support" and not any(m["id"] in a for a in agreements):
                agreements.append(f"{m['sender']} backs {m['recipient']} on "
                                  f"{', '.join(g.label(n) for n in m['node_ids'][:2]) or 'the shared concern'} [{m['id']}]")
        for q in st["questions"]:
            if q["answered"]:
                a_msg = next((m for m in msgs if m["sender"] == "user" and m["recipient"] == q["agent"]
                              and m["content"] == q["answer"]), None)
                agreements.append(f"User answered {q['agent']}'s question ('{q['answer']}') "
                                  f"[{q['id'].split('-q')[0]}-m{q['seq']}" + (f", {a_msg['id']}]" if a_msg else "]"))
        tensions = [{
            "between": t["between"], "topic": t["topic"],
            "resolution": t["resolution"] or "open: not resolved within the round budget",
        } for t in st["tensions"]]
        waiting = [q for q in st["questions"] if not q["answered"]]
        parts = [
            f"{len(msgs)} messages over {st['rounds']} round(s) across {len(AGENT_KEYS)} agents; "
            f"mean score moved from {base_avg} to {final}."
        ]
        if movers:
            parts.append("Largest revisions: " + ", ".join(f"{k} {d:+d}" for k, d in movers[:3]) + ".")
        if tensions:
            parts.append(f"{len(tensions)} tension(s) surfaced; "
                         f"{sum(1 for t in st['tensions'] if t['status'] in ('conceded', 'resolved'))} resolved.")
        if waiting:
            parts.append(f"{len(waiting)} question(s) still unanswered.")
        if st["topic"]:
            parts.insert(0, f"Topic: {st['topic']}.")
        return {"summary": " ".join(parts), "final_score": final,
                "agreements": agreements, "tensions": tensions}

    # -- LLM path ------------------------------------------------------
    def _memory(self, agent: str, limit: int = 14) -> str:
        rel = [m for m in self.st["messages"]
               if m["recipient"] in (agent, "all") or m["sender"] == agent or m["sender"] == "user"]
        lines = [f"[{m['id']} r{m['round']}] {m['sender']}->{m['recipient']} ({m['type']}): {m['content']}"
                 for m in rel[-limit:]]
        text = "\n".join(lines)
        return text[-LLM_PROMPT_CHAR_BUDGET // 2:]

    def _llm_step(self, rnd: int, agent: str) -> bool:
        st, g = self.st, self.g
        if st["llm_calls"] >= LLM_CALL_BUDGET:
            return False
        goals = {
            1: "State your single most important claim about this architecture.",
            2: "React to other agents: challenge, support or request_evidence. Ask the user a question only if evidence is missing.",
            3: "Resolve open tensions: concede, answer evidence requests, or revise_score.",
        }.get(rnd, "Final refinement: answer open questions or revise_score.")
        findings = "\n".join(f"- [{f['severity']}] {f['title']} (node {f.get('node_id')})"
                             for f in st["findings"][agent][:5]) or "- none"
        facts = "\n".join(f"- {f['question']} -> {f['answer']}" for f in st["facts"].values()) or "- none"
        nodes = ", ".join(f"{i}={label}" for i, label in list(g.labels.items())[:40])
        prompt = (
            f"Round {rnd}/{st['rounds']}. {goals}\nTopic: {st['topic'] or 'overall architecture review'}\n"
            f"Nodes: {nodes}\nYour score: {st['base_scores'][agent] + st['deltas'][agent]}/100\n"
            f"Your findings:\n{findings}\nKnown user facts:\n{facts}\n"
            f"Conversation so far:\n{self._memory(agent) or '(none)'}\n"
        )[:LLM_PROMPT_CHAR_BUDGET]
        tools_used = 0
        obj: Any = None
        for _ in range(LLM_TOOL_CALLS_PER_STEP + 1):
            if st["llm_calls"] >= LLM_CALL_BUDGET:
                return False
            st["llm_calls"] += 1
            raw = llm_complete(_system_prompt(agent), prompt, task="a2a_turn", graph=(len(self.g.nodes), len(self.g.edges)))
            if not raw:
                return False
            obj = _extract_json(raw)
            if not isinstance(obj, dict):
                return False
            if "tool" in obj and tools_used < LLM_TOOL_CALLS_PER_STEP:
                tools_used += 1
                result = g.call(str(obj.get("tool")), str(obj.get("node_id")))
                prompt += f"\nTOOL RESULT {obj.get('tool')}({obj.get('node_id')}): {str(result)[:1200]}\n"
                continue
            break
        if not isinstance(obj, dict) or "tool" in obj:
            return False
        raw_msgs = obj.get("messages") if isinstance(obj.get("messages"), list) else [obj]
        emitted = 0
        for m in raw_msgs[:2]:
            if not isinstance(m, dict):
                continue
            mtype, content = m.get("type"), m.get("content")
            if mtype not in MESSAGE_TYPES or mtype == "verdict" or not isinstance(content, str) or not content.strip():
                continue
            recipient = m.get("recipient") if m.get("recipient") in _RECIPIENTS else "all"
            nodes_ = g.valid(m.get("node_ids"))
            if mtype == "question":
                key = "llm:" + agent + ":" + hashlib.sha1(content.lower().encode()).hexdigest()[:10]
                if key in st["considered"]:
                    continue
                st["considered"].append(key)
                if self._ask_or_reuse(agent, key, content.strip(), nodes_, rnd):
                    emitted += 1
                    break
                emitted += 1
                continue
            delta = None
            if mtype in ("revise_score", "concede"):
                try:
                    d = int(m.get("score_delta") or 0)
                except (TypeError, ValueError):
                    d = 0
                delta = {agent: d} if d else None
            self._emit(agent, recipient, mtype, content, nodes_, rnd, delta)
            emitted += 1
        return emitted > 0

    def _llm_verdict(self) -> dict | None:
        st = self.st
        if st["llm_calls"] >= LLM_CALL_BUDGET:
            return None
        transcript = "\n".join(f"[{m['id']}] {m['sender']}->{m['recipient']} ({m['type']}): {m['content']}"
                               for m in st["messages"])[-LLM_PROMPT_CHAR_BUDGET:]
        st["llm_calls"] += 1
        raw = llm_complete(
            "You are the mediator of a multi-agent architecture review. Respond ONLY with JSON: "
            '{"summary": str, "agreements": [str], "tensions": [{"between": [agent, agent], "topic": str, '
            '"resolution": str}]}. Cite message ids like [m3] in agreements and resolutions.',
            f"Final scores: {final_scores(st)}\nTranscript:\n{transcript}",
            task="a2a_verdict", graph=(len(self.g.nodes), len(self.g.edges)))
        obj = _extract_json(raw) if raw else None
        if not isinstance(obj, dict) or not isinstance(obj.get("summary"), str):
            return None
        fin = final_scores(st)
        tens = []
        for t in obj.get("tensions") or []:
            if isinstance(t, dict) and isinstance(t.get("between"), list) and len(t["between"]) == 2:
                tens.append({"between": [str(x) for x in t["between"]], "topic": str(t.get("topic", "")),
                             "resolution": str(t.get("resolution", ""))})
        return {
            "summary": obj["summary"],
            "final_score": round(sum(fin.values()) / len(AGENT_KEYS)),
            "agreements": [str(a) for a in (obj.get("agreements") or []) if isinstance(a, (str, int))],
            "tensions": tens,
        }


# --------------------------------------------------------------------------
# Convenience entry point (pure, in-memory) used by tests and the router
# --------------------------------------------------------------------------

def run_a2a(
    session_id: str,
    nodes: list[dict],
    edges: list[dict],
    rounds: int | None = None,
    topic: str | None = None,
    facts: list[dict] | None = None,
    use_llm: bool | None = None,
) -> tuple[dict, Engine]:
    state = new_state(session_id, nodes, edges, rounds, topic, facts, use_llm)
    eng = Engine(state, nodes, edges)
    eng.advance()
    return state, eng
