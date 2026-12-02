"""Multi-Agent Debate Service — simulates debates between architectural agents.

Participants are the real analysis agents from ``agents.AGENT_KEYS``; by default
scalability, security, reliability and cost take part.
Allows users to input a design dilemma, run a simulated discussion, and get a consensus recommendation.
"""

from typing import Any, Dict, List
from app.services.agents import AGENT_KEYS, AGENT_NAMES
from app.services.llm import llm_complete, _extract_json

DEFAULT_DEBATE_AGENTS = ["scalability", "security", "reliability", "cost"]

_FOCUS = {
    "scalability": "horizontal scaling, bottlenecks, partitioning",
    "security": "auth, threat surface, compliance",
    "reliability": "failure modes, redundancy, recovery",
    "performance": "latency, caching, hot paths",
    "cost": "infrastructure spend, resource waste",
    "maintainability": "modularity, coupling, operability",
    "observability": "logs, metrics, traces, alerting",
}


def normalize_agents(agents: List[str] | None) -> List[str]:
    """Keep only valid agent keys (deduplicated, in order); default subset if empty."""
    picked: List[str] = []
    for key in agents or []:
        if key in AGENT_KEYS and key not in picked:
            picked.append(key)
    return picked or list(DEFAULT_DEBATE_AGENTS)

def _debate_system(agents: List[str]) -> str:
    names = ", ".join(AGENT_NAMES[k] for k in agents)
    entries = ", \n".join(
        '    {"agent": "%s", "argument": "%s"}' % (AGENT_NAMES[k], f"Argument from the {_FOCUS[k]} viewpoint...")
        for k in agents
    )
    return (
        "You are a coordinator of a software architecture review board.\n"
        f"Simulate a constructive debate between these agents: {names} "
        "about a specific design dilemma. Each agent should argue strongly from its perspective.\n"
        "Respond ONLY with valid JSON in a code block using this schema:\n"
        "{\n"
        '  "topic": "dilemma description",\n'
        '  "debate_transcript": [\n' + entries + "\n  ],\n"
        '  "consensus_recommendation": "The final coordinated recommendation combining all points",\n'
        '  "trade_off_matrix": [\n'
        '    {"option": "Option A", "pros": ["Pro 1"], "cons": ["Con 1"]}\n'
        "  ]\n"
        "}"
    )


def _build_debate_prompt(topic: str, node_labels: List[str], agents: List[str]) -> str:
    names = ", ".join(AGENT_NAMES[k] for k in agents)
    return (
        f"Design Dilemma: {topic}\n"
        f"Context (Current system components): {', '.join(node_labels)}\n\n"
        f"Generate a debate transcript between: {names}. "
        "Each agent must give 1 solid paragraph arguing from their viewpoint. "
        "Synthesize their points into a coordinated final recommendation and produce a trade-off comparison matrix."
    )


def run_debate_llm(topic: str, nodes: List[dict], agents: List[str] | None = None) -> Dict[str, Any] | None:
    from app.services.diagram import node_labels as get_node_labels
    agents = normalize_agents(agents)
    labels = list(get_node_labels(nodes).values()) if nodes else []
    prompt = _build_debate_prompt(topic, labels, agents)
    result = llm_complete(_debate_system(agents), prompt, task="debate", graph=(len(nodes or []), 0))
    if not result:
        return None
    return _extract_json(result)

def _heuristic_argument(key: str, topic: str) -> str:
    return {
        "scalability": f"For '{topic}', we must evaluate the request throughput ceiling. If we choose a distributed system, we scale horizontally, but it adds network hops. We should ensure we partition keys properly to avoid hot spot bottlenecks.",
        "security": f"Security requires protecting data in-transit and at-rest. With '{topic}', we must implement strong access control lists (ACLs), TLS 1.3 encryption, and robust secret rotation. Any new endpoint or data store increases the attack surface.",
        "reliability": f"For '{topic}', we need explicit failure domains: replicas across availability zones, tested failover, and bounded blast radius. A single point of failure here would take every upstream dependent down with it.",
        "performance": f"With '{topic}', measure p95 latency on the hot path first. Caching and batching usually beat raw capacity, but every extra hop adds tail latency that must be budgeted.",
        "cost": f"From a FinOps perspective, direct virtual machines or persistent clusters for '{topic}' have high idle waste. Serverless or shared managed tiers are preferred for lower starting cost, scaling down when not in use.",
        "maintainability": f"Operational overhead is the main risk for '{topic}'. If we introduce highly complex orchestration, our build pipelines and deployment scripts get complicated. We should favor managed services and clear ownership boundaries.",
        "observability": f"Whatever we choose for '{topic}', it needs structured logs, RED metrics and trace propagation from day one, otherwise we cannot verify any of the claims made in this debate.",
    }[key]


def run_debate_heuristic(topic: str, nodes: List[dict], agents: List[str] | None = None) -> Dict[str, Any]:
    # Heuristic fallback if no LLM
    agents = normalize_agents(agents)
    transcript = [
        {"agent": AGENT_NAMES[key], "argument": _heuristic_argument(key, topic)}
        for key in agents
    ]

    consensus = (
        f"Consensus recommendation on '{topic}': "
        "A hybrid approach is recommended. Begin with a managed service (e.g. cloud managed cache or DB) "
        "to satisfy operational simplicity and Security defaults, while configuring autoscaling thresholds to manage Cost."
    )

    trade_offs = [
        {
            "option": "Managed Cloud Service",
            "pros": ["High uptime", "Simple setup", "Built-in security patches"],
            "cons": ["Higher monthly base cost", "Vendor lock-in potential"]
        },
        {
            "option": "Self-Hosted Cluster",
            "pros": ["Full configuration control", "Lower raw resource cost at massive scale"],
            "cons": ["High operational maintenance overhead", "Complex security hardening required"]
        }
    ]

    return {
        "topic": topic,
        "debate_transcript": transcript,
        "consensus_recommendation": consensus,
        "trade_off_matrix": trade_offs
    }

def run_debate(topic: str, nodes: List[dict], agents: List[str] | None = None) -> Dict[str, Any]:
    agents = normalize_agents(agents)
    llm_res = run_debate_llm(topic, nodes, agents)
    if llm_res and "debate_transcript" in llm_res:
        return llm_res
    return run_debate_heuristic(topic, nodes, agents)
