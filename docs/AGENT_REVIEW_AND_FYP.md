# ArchMind AI: Agent review, A2A/A2C roadmap, and final-year project ideas

Status: review based on reading `backend/app/services/{pipeline,agents,mediator,debate,knowledge_graph}.py`.
Items marked **(verified)** were seen directly in code; items marked **(proposed)** are design work not yet built.

## 1. How the agents are connected today

- **Seven independent specialists** (scalability, security, reliability, performance, cost, maintainability, observability) each analyse the same node/edge graph in parallel. They never see each other's output. **(verified)**
- **One-way mediator.** `mediator.py` receives all findings after the fact and asks one LLM call to reconcile conflicts. Agents cannot respond to the mediator. **(verified)**
- **Debate is simulated.** `debate.py` asks a single LLM call to write all four "agent" voices at once, so it is a script, not a conversation between agents. **(verified)**
- **Knowledge graph is not used by agents.** `knowledge_graph.py` computes neighbours, dependency chains and impact, but agents do not call it as a tool. **(verified)**

### Inconsistencies found
| Where | Issue |
|---|---|
| `pipeline.py` `PIPELINE_STEPS` | Lists Scalability, Reliability, Security, Cost, **DevOps**, **Database** agents, but the engine runs the 7 agents above (Performance, Maintainability, Observability are not shown, DevOps and Database are not agents). Progress UI does not match reality. |
| `debate.py` | Uses 4 agents including DevOps, which is not one of the 7 analysis agents. |
| Findings | `Finding` carries an optional `node_id`, but findings are not rendered back onto the diagram map. |

## 2. Proposed features (proposed)

### 2.1 Agent-to-Agent (A2A) message bus
- Typed messages: `claim`, `challenge`, `support`, `request_evidence`, `revise_score`, `concede`.
- Each agent is its own LLM call with its own memory, run for N bounded rounds (default 3) with a token and time budget.
- Agents get tools: `get_neighbors`, `get_dependencies`, `impact_of(node)` from the existing knowledge graph, so claims are grounded in the diagram.
- Output: a replayable transcript, per-agent score deltas caused by the conversation, and a mediator verdict that cites message ids.
- Fallback: keep the current heuristic path when no LLM is configured.

### 2.2 Agent-to-Client (A2C)
- Agents can ask the user a clarifying question mid-run ("Is the orders DB multi-AZ?") and pause that agent until answered (human-in-the-loop).
- User can also reply into a thread with a single agent or interject in an A2A debate.
- Answers become facts stored on the analysis so later runs do not re-ask.

### 2.3 Map features (interpreting "use the map" as the architecture diagram)
- Click a node: show findings, agent conversation snippets, upstream/downstream blast radius.
- Overlay modes: severity heat, cost, latency path, "who is arguing about this node".
- Drag-and-drop editing: move, add or remove components and edges, then **incremental re-analysis** of only the affected agents and a before/after score diff.
- Animate the A2A conversation as messages travelling between agent nodes and the components they refer to.

### 2.4 Prerequisite fixes
1. Make `PIPELINE_STEPS` derive from `AGENT_KEYS` so the UI is truthful.
2. Unify debate participants with the 7 agents.
3. Expose knowledge-graph functions as agent tools.
4. Persist transcripts (new table: `agent_messages`).

## 3. Assumptions to confirm
- "drug" read as **drag**, "map" read as the architecture diagram or heatmap, "a2c" read as **agent-to-client/human**. "All such accounts" was unclear; treated as "all such concepts".

## 4. Final-year project ideas

| # | Title | Core idea | Evaluation |
|---|---|---|---|
| 1 | **Debating Reviewers: grounded multi-agent architecture critique** | A2A bus where specialist agents challenge each other using graph tools | Compare against single-prompt baseline on issue recall, precision, and expert agreement on a labelled set of 50 architectures |
| 2 | **Human-in-the-loop architecture review (A2C)** | Agents ask targeted questions; measure how clarification changes findings | Score change per question, user effort, false-positive rate before vs after answers |
| 3 | **Interactive architecture map with incremental re-analysis** | Drag edits trigger partial agent re-runs and diffs | Latency and token cost vs full re-run; user study on task completion time |
| 4 | **Conflict resolution among specialist agents** | Study tensions (cost vs reliability) and learn a mediator policy | Agreement with senior-architect rulings; calibration of confidence scores |
| 5 | **Architecture blast-radius and failure prediction** | Graph centrality plus chaos simulation to predict outage impact | Correlation with injected-failure results on sample systems |
| 6 | **Benchmark and dataset of reviewed architectures** | Curate labelled diagrams and expert findings to evaluate review agents | Inter-annotator agreement; baseline results for 3 models |

### Suggested scope for one project
Pick #1 plus the map visualisation from #3: it reuses the existing pipeline, gives a clear baseline comparison, and produces a demo that is easy to present.

## 5. Implementation status (built and verified)
- **Prerequisite fixes (2.4):** done. Pipeline steps derive from the 7 agents; debate uses real agent keys.
- **A2A bus + persistence:** done (`backend/app/services/a2a.py`, `routers/a2a.py`, tables + migration `6a_add_a2a_tables`). Heuristic path is deterministic and tested; the LLM path is implemented with per-step fallback but was not exercised without a configured provider.
- **A2C questions:** done (pause/resume, 3-question cap, fact reuse across sessions).
- **Map:** done (`src/components/map/*`, Map mode in Analysis Detail and in the Agent Room): severity / conversation / blast-radius overlays, node drawer, edit mode, incremental re-analysis diff.
- **Agent Room:** done (`/analyses/:id/agents-room`): transcript, replay, verdict, score deltas, question cards.
- **Verified end-to-end** against a real running API on a Mermaid diagram: pipeline -> debate -> 3 questions answered -> complete session -> re-analysis of 3 affected agents.
- **Known gap:** older alembic migrations are Postgres-only, so a fresh SQLite database cannot be created through `init_db` (pre-existing; the new migration itself is dialect-agnostic).
- **Not yet done for an FYP:** the labelled architecture dataset and baseline evaluation harness (ideas 1, 6).

## 6. Original delivery order (for reference)
1. Finish UI redesign (in progress).
2. Prerequisite fixes (2.4).
3. A2A bus and transcript storage.
4. Map integration.
5. A2C questions.
6. Evaluation harness for the chosen project.
