import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AISettings } from "@/components/ai-settings";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const providers = [
  {
    id: "openai",
    label: "OpenAI",
    capabilities: ["chat", "reasoning"],
    default_models: { chat: "gpt-4.1" },
    requires_credentials: true,
    models: [
      {
        model: "gpt-4.1",
        capabilities: ["chat"],
        dimensions: [],
        reasoning_efforts: [],
        context_window: 1000000,
      },
      {
        model: "o4-mini",
        capabilities: ["chat", "reasoning"],
        dimensions: [],
        reasoning_efforts: ["low", "medium", "high"],
        context_window: 200000,
      },
    ],
  },
  {
    id: "anthropic",
    label: "Anthropic",
    capabilities: ["chat", "reasoning"],
    default_models: { chat: "claude-sonnet-4-5" },
    requires_credentials: true,
    models: [
      {
        model: "claude-sonnet-4-5",
        capabilities: ["chat", "reasoning"],
        dimensions: [],
        reasoning_efforts: ["low", "medium", "high"],
        context_window: 200000,
      },
    ],
  },
  {
    id: "local",
    label: "Local (CPU)",
    capabilities: ["embeddings", "rerank"],
    default_models: {
      embeddings: "intfloat/multilingual-e5-small",
      rerank: "ms-marco-MiniLM-L-6-v2",
    },
    requires_credentials: false,
    models: [
      {
        model: "intfloat/multilingual-e5-small",
        capabilities: ["embeddings"],
        dimensions: [384],
        reasoning_efforts: [],
        context_window: null,
      },
      {
        model: "ms-marco-MiniLM-L-6-v2",
        capabilities: ["rerank"],
        dimensions: [],
        reasoning_efforts: [],
        context_window: null,
      },
    ],
  },
];

const baseSettings = {
  semantic_enabled: false,
  embedding_provider: "local",
  embedding_model: "intfloat/multilingual-e5-small",
  embedding_dimensions: 384,
  embedding_generation: "gen-default",
  rerank_enabled: false,
  rerank_provider: "local",
  rerank_model: "ms-marco-MiniLM-L-6-v2",
  monthly_budget_usd: null,
  soft_warning_percent: 80,
  allow_personal_credentials: true,
  assistant_enabled: false,
  default_provider: null,
  default_model: null,
  default_reasoning_effort: null,
  reembed_status: null,
  reembed_target_provider: null,
  reembed_target_model: null,
  reembed_target_generation: null,
  embedding_ready: true,
  rerank_ready: true,
  user_monthly_budget_usd: null,
};

const usage = {
  period: "2026-12",
  currency: "USD",
  pricing_version: "2026-12-19",
  estimated: true,
  user: {
    requests: 2,
    input_tokens: 800,
    output_tokens: 0,
    total_tokens: 1000,
    estimated_cost: 0.12,
    currency: "USD",
    by_feature: [{ feature: "query_embedding", requests: 2, total_tokens: 1000, estimated_cost: 0.12 }],
    by_model: [
      {
        provider: "local",
        model: "intfloat/multilingual-e5-small",
        requests: 2,
        total_tokens: 1000,
        estimated_cost: 0.12,
      },
    ],
    budget: {
      monthly_budget_usd: 5,
      spent_usd: 0.12,
      ratio: 0.024,
      soft_limit_reached: false,
      hard_cap_reached: false,
    },
  },
  workspace: {
    requests: 3,
    input_tokens: 2000,
    output_tokens: 0,
    total_tokens: 2000,
    estimated_cost: 0.5,
    currency: "USD",
    by_feature: [],
    by_model: [],
    budget: {
      monthly_budget_usd: 10,
      spent_usd: 9,
      ratio: 0.9,
      soft_limit_reached: true,
      hard_cap_reached: false,
    },
  },
};

function makeFetchMock() {
  let currentSettings = { ...baseSettings };
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    if (url.endsWith("/ai/providers") && method === "GET") {
      return json({ providers });
    }
    if (url.endsWith("/ai/credentials") && method === "GET") {
      return json({
        items: [
          {
            id: "cred-1",
            provider: "openai",
            scope: "tenant",
            label: "Workspace OpenAI",
            credential_hint: "val…3456",
            status: "active",
            config: { default_model: "gpt-4.1" },
            last_verified_at: null,
            created_at: "2026-12-19T10:00:00Z",
            updated_at: "2026-12-19T10:00:00Z",
          },
        ],
      });
    }
    if (url.endsWith("/ai/credentials") && method === "POST") {
      return json(
        {
          id: "cred-2",
          provider: "openai",
          scope: "user",
          label: "",
          credential_hint: "new…2345",
          status: "active",
          config: {},
          last_verified_at: null,
          created_at: "2026-12-19T10:00:00Z",
          updated_at: "2026-12-19T10:00:00Z",
        },
        201,
      );
    }
    if (url.endsWith("/ai/credentials/cred-1/verify") && method === "POST") {
      return json({ status: "verified", provider: "openai", models: ["gpt-4.1"] });
    }
    if (url.endsWith("/ai/settings") && method === "GET") {
      return json(currentSettings);
    }
    if (url.endsWith("/ai/settings") && method === "PATCH") {
      const patch = JSON.parse((init?.body as string) ?? "{}");
      currentSettings = { ...currentSettings, ...patch };
      return json(currentSettings);
    }
    if (url.endsWith("/ai/usage") && method === "GET") {
      return json(usage);
    }
    if (url.endsWith("/ai/semantic/backfill") && method === "POST") {
      return json({ status: "queued" }, 202);
    }
    if (url.endsWith("/search/reindex") && method === "POST") {
      return json({ status: "queued" }, 202);
    }
    if (url.endsWith("/ai/user-settings") && method === "GET") {
      return json({
        monthly_budget_usd: null,
        default_provider: null,
        default_model: null,
        default_reasoning_effort: null,
        assistant_opt_out: false,
      });
    }
    if (url.endsWith("/ai/user-settings") && method === "PATCH") {
      const patch = JSON.parse((init?.body as string) ?? "{}");
      return json({
        monthly_budget_usd: patch.monthly_budget_usd,
        default_provider: patch.default_provider ?? null,
        default_model: patch.default_model ?? null,
        default_reasoning_effort: patch.default_reasoning_effort ?? null,
        assistant_opt_out: patch.assistant_opt_out ?? false,
      });
    }
    return json({ detail: `unhandled ${method} ${url}` }, 404);
  });
}

function renderAISettings(role: Workspace["role"] = "owner") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <AISettings userId="user-1" workspace={{ ...workspace, role }} />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AISettings", () => {
  it("shows usage, manages credentials, settings, budgets and admin actions", async () => {
    const fetchMock = makeFetchMock();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderAISettings("owner");

    expect(await screen.findByText("AI usage this month")).toBeInTheDocument();
    expect(screen.getByText("You")).toBeInTheDocument();
    expect(screen.getByText("Workspace (tenant credentials only)")).toBeInTheDocument();
    expect(screen.getByText(/Requests: 2/)).toBeInTheDocument();
    expect(screen.getByText(/Approaching the monthly budget/)).toBeInTheDocument();
    expect(screen.getByText(/val…3456/)).toBeInTheDocument();
    const providerOptions = Array.from(
      (screen.getByLabelText("Provider") as HTMLSelectElement).options,
    ).map((option) => option.value);
    expect(providerOptions).toContain("openai");
    expect(providerOptions).not.toContain("local");
    expect(screen.getAllByText(/Estimated cost/).length).toBeGreaterThan(0);

    await user.click(screen.getByRole("button", { name: "Verify" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) => String(call[0]).endsWith("/ai/credentials/cred-1/verify"),
        ),
      ).toBe(true),
    );
    expect(await screen.findByText("Credential verified.")).toBeInTheDocument();

    await user.type(screen.getByLabelText("API key"), "new-key-value-123");
    await user.click(screen.getByRole("button", { name: "Add credential" }));
    await waitFor(() => {
      const post = fetchMock.mock.calls.find(
        (call) =>
          String(call[0]).endsWith("/ai/credentials") &&
          (call[1] as RequestInit | undefined)?.method === "POST",
      );
      expect(post).toBeTruthy();
      const body = JSON.parse((post?.[1] as RequestInit).body as string);
      expect(body.provider).toBe("openai");
      expect(body.api_key).toBe("new-key-value-123");
      expect(body.scope).toBe("user");
    });
    expect(await screen.findByText("Credential added.")).toBeInTheDocument();

    await user.click(screen.getByLabelText("Semantic search (embeddings)"));
    fireEvent.change(screen.getByLabelText("Embedding model"), {
      target: { value: "intfloat/multilingual-e5-small" },
    });
    await user.type(screen.getByLabelText("Monthly budget (USD)"), "10");
    await user.click(screen.getByRole("button", { name: "Save AI settings" }));
    await waitFor(() => {
      const patch = fetchMock.mock.calls.find(
        (call) =>
          String(call[0]).endsWith("/ai/settings") &&
          (call[1] as RequestInit | undefined)?.method === "PATCH",
      );
      expect(patch).toBeTruthy();
      const body = JSON.parse((patch?.[1] as RequestInit).body as string);
      expect(body.semantic_enabled).toBe(true);
      expect(body.embedding_provider).toBe("local");
      expect(body.embedding_model).toBe("intfloat/multilingual-e5-small");
      expect(body.monthly_budget_usd).toBe(10);
      expect(body.allow_personal_credentials).toBe(true);
    });
    expect(await screen.findByText("AI settings saved.")).toBeInTheDocument();

    await user.click(screen.getByLabelText("Enable AI assistant"));
    await user.selectOptions(screen.getByLabelText("Workspace default provider"), "openai");
    expect(screen.getByLabelText("Assistant Default model")).toHaveValue("gpt-4.1");
    await user.selectOptions(screen.getByLabelText("Assistant Default model"), "o4-mini");
    await user.selectOptions(screen.getByLabelText("Assistant Reasoning effort"), "high");
    await user.click(screen.getByRole("button", { name: "Save AI settings" }));
    await waitFor(() => {
      const patches = fetchMock.mock.calls.filter(
        (call) =>
          String(call[0]).endsWith("/ai/settings") &&
          (call[1] as RequestInit | undefined)?.method === "PATCH",
      );
      const body = JSON.parse((patches.at(-1)?.[1] as RequestInit).body as string);
      expect(body.assistant_enabled).toBe(true);
      expect(body.default_provider).toBe("openai");
      expect(body.default_model).toBe("o4-mini");
      expect(body.default_reasoning_effort).toBe("high");
    });

    await user.click(screen.getByRole("button", { name: "Run backfill" }));
    expect(await screen.findByText("Backfill queued.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reindex search" }));
    expect(await screen.findByText("Search reindex queued.")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Your monthly budget (USD)"), "5");
    await user.click(screen.getByRole("button", { name: "Save budget" }));
    await waitFor(() => {
      const patch = fetchMock.mock.calls.find(
        (call) =>
          String(call[0]).endsWith("/ai/user-settings") &&
          (call[1] as RequestInit | undefined)?.method === "PATCH",
      );
      expect(patch).toBeTruthy();
      expect(JSON.parse((patch?.[1] as RequestInit).body as string)).toEqual({
        monthly_budget_usd: 5,
        default_provider: null,
        default_model: null,
        default_reasoning_effort: null,
        assistant_opt_out: false,
      });
    });
    expect(await screen.findByText("Budget saved.")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Your default provider"), "anthropic");
    expect(screen.getByLabelText("Your default model")).toHaveValue("claude-sonnet-4-5");
    await user.click(screen.getByLabelText("Opt out of the AI assistant"));
    await user.click(screen.getByRole("button", { name: "Save budget" }));
    await waitFor(() => {
      const patches = fetchMock.mock.calls.filter(
        (call) =>
          String(call[0]).endsWith("/ai/user-settings") &&
          (call[1] as RequestInit | undefined)?.method === "PATCH",
      );
      const body = JSON.parse((patches.at(-1)?.[1] as RequestInit).body as string);
      expect(body.default_provider).toBe("anthropic");
      expect(body.default_model).toBe("claude-sonnet-4-5");
      expect(body.assistant_opt_out).toBe(true);
    });
  });

  it("hides workspace settings from members but keeps personal credentials", async () => {
    vi.stubGlobal("fetch", makeFetchMock());
    renderAISettings("member");
    expect(await screen.findByText("AI usage this month")).toBeInTheDocument();
    expect(screen.queryByText("Workspace AI settings")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Scope")).not.toBeInTheDocument();
    expect(screen.getByLabelText("API key")).toBeInTheDocument();
  });
});
