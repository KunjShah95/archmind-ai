import { describe, it, expect } from "vitest";
import { budgetLevel, budgetPercent, formatRelative, formatUsd, maskHint, tierStyle, TASK_OPTIONS } from "@/components/llm/format";

describe("llm format helpers", () => {
  it("formats currency with adaptive precision", () => {
    expect(formatUsd(0)).toBe("$0.00");
    expect(formatUsd(0.00421)).toBe("$0.0042");
    expect(formatUsd(12.345)).toBe("$12.35");
    expect(formatUsd(1234.5)).toBe("$1,235");
    expect(formatUsd(null)).toBe("—");
  });
  it("masks key hints to the last four characters", () => {
    expect(maskHint("sk-...abcd")).toBe("••••abcd");
    expect(maskHint("••••wxyz")).toBe("••••wxyz");
    expect(maskHint("")).toBe("••••");
  });
  it("computes budget percentage and level", () => {
    expect(budgetPercent(35, 50)).toBe(70);
    expect(budgetPercent(60, 50)).toBe(120);
    expect(budgetPercent(5, null)).toBeNull();
    expect(budgetPercent(5, 0)).toBeNull();
    expect(budgetLevel(70)).toBe("ok");
    expect(budgetLevel(85)).toBe("warn");
    expect(budgetLevel(100)).toBe("over");
  });
  it("maps tiers to distinct styles, falling back for unknown tiers", () => {
    expect(tierStyle("light").label).toBe("Light");
    expect(tierStyle("heavy").chart).not.toBe(tierStyle("light").chart);
    expect(tierStyle("weird").label).toBe("Standard");
  });
  it("offers only task ids the backend route-preview endpoint accepts", () => {
    // Keep this set in sync with llm_router.TASK_WEIGHTS (backend/app/services/llm_router.py).
    const backendTasks = new Set([
      "chat", "summary", "doc_snippets", "api_review", "learning", "standard",
      "agent_analysis", "simulation", "chaos", "benchmark", "iac_review", "db_review",
      "generator", "pair_architect", "a2a_turn", "mediator", "redesign", "a2a_verdict",
      "debate", "executive_report", "vision_extraction",
    ]);
    expect(TASK_OPTIONS.length).toBeGreaterThan(0);
    for (const option of TASK_OPTIONS) expect(backendTasks.has(option.value)).toBe(true);
  });
  it("formats relative times", () => {
    const now = Date.parse("2026-01-02T00:00:00Z");
    expect(formatRelative(null)).toBe("Never");
    expect(formatRelative("2026-01-01T23:59:30Z", now)).toBe("just now");
    expect(formatRelative("2026-01-01T22:00:00Z", now)).toBe("2h ago");
    expect(formatRelative("2025-12-30T00:00:00Z", now)).toBe("3d ago");
  });
});
