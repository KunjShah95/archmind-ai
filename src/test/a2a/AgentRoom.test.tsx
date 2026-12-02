import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "@testing-library/jest-dom";
import AgentRoom from "@/pages/AgentRoom";
import type { A2ASession } from "@/lib/types";

vi.mock("@/components/map/ArchMap", () => ({
  ArchMap: (p: { highlightNodeIds?: string[] }) => <div data-testid="map">highlight:{(p.highlightNodeIds ?? []).join(",")}</div>,
}));

const mk = (seq: number, o: Partial<A2ASession["messages"][number]> = {}) => ({
  id: `m${seq}`, seq, round: 1, sender: "reliability" as const, recipient: "all" as const, type: "claim" as const,
  content: `Message number ${seq}`, node_ids: [], score_delta: null, created_at: "", ...o,
});

const { scores } = vi.hoisted(() => ({
  scores: { scalability: 70, security: 70, reliability: 60, performance: 70, cost: 70, maintainability: 70, observability: 70 },
}));
const session: A2ASession = {
  id: "s1", analysis_id: "a1", status: "waiting_user", rounds: 2,
  messages: [mk(1, { node_ids: ["db"] }), mk(2, { sender: "cost", recipient: "reliability", type: "challenge", score_delta: { cost: -3 } })],
  questions: [{ id: "q1", agent: "reliability", question: "Is the DB multi-AZ?", node_ids: ["db"], answered: false, answer: null }],
  verdict: null, score_deltas: { cost: -3 }, base_scores: scores, final_scores: { ...scores, cost: 67 },
  created_at: "",
};
const complete: A2ASession = {
  ...session, status: "complete",
  messages: [...session.messages, mk(3, { sender: "user", recipient: "reliability", type: "answer", content: "No" })],
  questions: [{ ...session.questions[0], answered: true, answer: "No" }],
  verdict: { summary: "Fix the DB first.", final_score: 66, agreements: ["Replicate DB"], tensions: [{ between: ["cost", "reliability"], topic: "Replica spend", resolution: "Smallest class" }] },
};

vi.mock("@/lib/api", () => ({
  api: {
    getAnalysis: vi.fn().mockResolvedValue({
      id: "a1", name: "Test arch", status: "ready", scores, findings: [],
      diagram_nodes: [{ id: "db", position: { x: 0, y: 0 }, data: { label: "Orders DB" } }], diagram_edges: [],
    }),
    latestA2A: vi.fn(),
    runA2A: vi.fn(),
    answerA2A: vi.fn(),
  },
}));

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/analyses/a1/agents-room"]}>
        <Routes><Route path="/analyses/:id/agents-room" element={<AgentRoom />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("AgentRoom", () => {
  beforeEach(async () => {
    const { api } = await import("@/lib/api");
    vi.mocked(api.latestA2A).mockResolvedValue(session);
  });

  it("renders transcript, score deltas, replay bar and a pending question", async () => {
    setup();
    expect(await screen.findByText("Message number 1")).toBeInTheDocument();
    expect(screen.getByText("Is the DB multi-AZ?", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByTestId("replay-bar")).toBeInTheDocument();
    expect(screen.getByTestId("score-strip")).toHaveTextContent("70 → 67");
    expect(screen.getByText("Challenge")).toBeInTheDocument();
  });

  it("submits a quick answer and shows the verdict after completion", async () => {
    const { api } = await import("@/lib/api");
    vi.mocked(api.answerA2A).mockResolvedValue(complete);
    setup();
    await screen.findByTestId("question-card");
    await userEvent.click(screen.getByRole("button", { name: "No" }));
    await waitFor(() => expect(api.answerA2A).toHaveBeenCalledWith("a1", "s1", { question_id: "q1", answer: "No" }));
    expect(await screen.findByTestId("verdict-card")).toHaveTextContent("Fix the DB first.");
    expect(screen.queryByTestId("question-card")).not.toBeInTheDocument();
    expect(screen.getByTestId("msg-3")).toHaveTextContent("Your answer");
  });

  it("scrubbing the replay hides later messages and highlights the focused message's nodes", async () => {
    setup();
    await screen.findByText("Message number 2");
    await userEvent.click(screen.getByRole("button", { name: "Previous message" }));
    expect(screen.queryByText("Message number 2")).not.toBeInTheDocument();
    expect(screen.getByTestId("map")).toHaveTextContent("highlight:db");
    expect(screen.queryByTestId("question-card")).not.toBeInTheDocument();
  });

  it("starts a debate with chosen rounds", async () => {
    const { api } = await import("@/lib/api");
    vi.mocked(api.latestA2A).mockResolvedValue(null);
    vi.mocked(api.runA2A).mockResolvedValue(complete);
    setup();
    await screen.findByText(/No debate yet/);
    await userEvent.click(screen.getByRole("button", { name: "5" }));
    await userEvent.click(screen.getByRole("button", { name: /Start debate/ }));
    await waitFor(() => expect(api.runA2A).toHaveBeenCalledWith("a1", { rounds: 5 }));
  });
});
