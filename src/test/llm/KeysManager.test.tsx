import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { KeysManager } from "@/components/llm/KeysManager";
import { ApiError } from "@/lib/api";

const SECRET = "sk-test-SUPERSECRET-1234567890";

vi.mock("@/lib/api", async (orig) => {
  const mod = await orig<typeof import("@/lib/api")>();
  return {
    ...mod,
    api: {
      llmProviders: vi.fn(),
      llmKeys: vi.fn(),
      llmAddKey: vi.fn(),
      llmTestKey: vi.fn(),
      llmDeleteKey: vi.fn(),
    },
  };
});
import { api } from "@/lib/api";
const m = api as unknown as Record<string, ReturnType<typeof vi.fn>>;

const providers = [
  { provider: "openai", label: "OpenAI", supports_vision: true, requires_base_url: false, default_models: { light: "a", standard: "b", heavy: "c" } },
  { provider: "custom", label: "Custom endpoint", supports_vision: false, requires_base_url: true, default_models: { light: "x", standard: "y", heavy: "z" } },
];

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const utils = render(
    <QueryClientProvider client={qc}>
      <KeysManager />
    </QueryClientProvider>,
  );
  return { qc, ...utils };
}

async function openDialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: /add key/i }));
  return await screen.findByLabelText("API key");
}

describe("KeysManager", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    m.llmProviders.mockResolvedValue(providers);
    m.llmKeys.mockResolvedValue([
      { id: "k1", provider: "openai", label: "Prod", key_hint: "abcd", base_url: null, models: null, status: "active", last_used_at: null, created_at: "2026-01-01T00:00:00Z" },
    ]);
  });

  it("lists keys with masked hint only", async () => {
    setup();
    expect(await screen.findByText("Prod")).toBeInTheDocument();
    expect(screen.getByText("••••abcd")).toBeInTheDocument();
  });

  it("clears the key field after a successful submit and never renders it", async () => {
    m.llmAddKey.mockResolvedValue({ id: "k2" });
    const user = userEvent.setup();
    const { qc } = setup();
    const input = await openDialog(user);
    expect(input).toHaveAttribute("type", "password");
    expect(input).toHaveAttribute("autocomplete", "off");
    await user.type(input, SECRET);
    await user.click(screen.getAllByRole("button", { name: "Add key" }).pop()!);
    await waitFor(() => expect(m.llmAddKey).toHaveBeenCalledTimes(1));
    expect(m.llmAddKey.mock.calls[0][0]).toMatchObject({ provider: "openai", api_key: SECRET });
    await waitFor(() => expect(screen.queryByTestId("add-key-form")).not.toBeInTheDocument());
    expect(document.body.innerHTML).not.toContain(SECRET);
    expect(JSON.stringify(qc.getQueryCache().getAll().map((q) => q.state.data))).not.toContain(SECRET);
    expect(JSON.stringify(qc.getMutationCache().getAll().map((x) => x.state.variables ?? null))).not.toContain(SECRET);
  });

  it("clears the key field after a failed submit and shows the server detail", async () => {
    m.llmAddKey.mockRejectedValue(new ApiError("Encryption key not configured on server", 503));
    const user = userEvent.setup();
    setup();
    const input = (await openDialog(user)) as HTMLInputElement;
    await user.type(input, SECRET);
    await user.click(screen.getAllByRole("button", { name: "Add key" }).pop()!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Encryption key not configured on server");
    expect(screen.getByRole("alert")).toHaveTextContent(/encryption is not configured/i);
    expect(input.value).toBe("");
    expect(document.body.innerHTML).not.toContain(SECRET);
  });

  it("shows base URL only for providers that require it", async () => {
    const user = userEvent.setup();
    setup();
    await openDialog(user);
    expect(screen.queryByLabelText("Base URL")).not.toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: "Provider" }));
    await user.click(await screen.findByRole("option", { name: "Custom endpoint" }));
    expect(await screen.findByLabelText("Base URL")).toBeInTheDocument();
  });
});
