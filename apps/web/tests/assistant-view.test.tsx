import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AssistantView } from "@/components/assistant-view";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = {
  id: "ws-1",
  slug: "personal",
  name: "Personal",
  role: "owner",
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const providers = {
  providers: [
    {
      id: "openai",
      label: "OpenAI",
      capabilities: ["chat", "reasoning"],
      default_models: { chat: "gpt-4.1" },
      requires_credentials: true,
      models: [
        { model: "gpt-4.1", capabilities: ["chat"], dimensions: [], reasoning_efforts: [], context_window: 100000 },
        { model: "o4-mini", capabilities: ["chat", "reasoning"], dimensions: [], reasoning_efforts: ["low", "medium", "high"], context_window: 200000 },
      ],
    },
    {
      id: "anthropic",
      label: "Anthropic",
      capabilities: ["chat", "reasoning"],
      default_models: { chat: "claude-sonnet-4-5" },
      requires_credentials: true,
      models: [
        { model: "claude-sonnet-4-5", capabilities: ["chat", "reasoning"], dimensions: [], reasoning_efforts: ["low", "medium", "high"], context_window: 200000 },
      ],
    },
    {
      id: "local",
      label: "Local (CPU)",
      capabilities: ["embeddings", "rerank"],
      default_models: { embeddings: "intfloat/multilingual-e5-small" },
      requires_credentials: false,
      models: [],
    },
  ],
};

const settingsEnabled = {
  semantic_enabled: false,
  embedding_provider: "local",
  embedding_model: "intfloat/multilingual-e5-small",
  embedding_dimensions: 384,
  embedding_generation: "gen",
  rerank_enabled: false,
  rerank_provider: "local",
  rerank_model: "ms-marco-MiniLM-L-6-v2",
  monthly_budget_usd: null,
  soft_warning_percent: 80,
  allow_personal_credentials: true,
  assistant_enabled: true,
  default_provider: "openai",
  default_model: "gpt-4.1",
  default_reasoning_effort: null,
  reembed_status: null,
  reembed_target_provider: null,
  reembed_target_model: null,
  reembed_target_generation: null,
  embedding_ready: true,
  rerank_ready: true,
  user_monthly_budget_usd: null,
};

const userSettings = {
  monthly_budget_usd: null,
  default_provider: null,
  default_model: null,
  default_reasoning_effort: null,
  assistant_opt_out: false,
};

const documents = {
  items: [
    { id: "doc-1", title: "Garden notes", version: 1, created_at: "2026-12-20T10:00:00Z", updated_at: "2026-12-20T10:00:00Z", space_id: null, inbox: true },
  ],
  next_cursor: null,
};

interface State {
  settings: Record<string, unknown>;
  userSettings: Record<string, unknown>;
  credentials: Array<{ id: string; provider: string; status?: string }>;
  threads: Array<{ id: string; title: string; created_at: string; updated_at: string }>;
  threadDetail?: Record<string, unknown>;
  actionStatus?: "pending" | "applied" | "cancelled";
  assistantResponse?: () => Response;
  requests: Array<{ url: string; method: string; body?: string }>;
}

function makeFetch(state: State) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    state.requests.push({ url, method, body: init?.body as string | undefined });
    if (url === "/api/assistant" && method === "POST") {
      return state.assistantResponse
        ? state.assistantResponse()
        : new Response("Answer [1]", {
            status: 200,
            headers: {
              "content-type": "text/plain",
              "x-assistant-thread-id": "thread-1",
              "x-assistant-request-id": "req-1",
            },
          });
    }
    const path = url.replace(/^\/api\/backend/, "");
    if (path.endsWith("/ai/settings")) return json(state.settings);
    if (path.endsWith("/ai/user-settings")) return json(state.userSettings);
    if (path.endsWith("/ai/providers")) return json(providers);
    if (path.endsWith("/ai/credentials")) return json({ items: state.credentials });
    if (path.endsWith("/ai/threads") && method === "GET") return json({ items: state.threads });
    if (path.includes("/ai/threads/") && method === "DELETE") {
      const id = path.split("/").pop();
      state.threads = state.threads.filter((item) => item.id !== id);
      return new Response(null, { status: 204 });
    }
    if (path.includes("/ai/threads/") && method === "GET") {
      const detail = state.threadDetail ?? { id: "thread-1", title: "t", created_at: "2026-12-20T10:00:00Z", updated_at: "2026-12-20T10:00:00Z", messages: [], pending_actions: [] };
      const actions = ((detail.pending_actions as Array<Record<string, unknown>>) ?? []).map((action) => ({
        ...action,
        status: state.actionStatus ?? action.status,
        result_document_id:
          action.result_document_id ?? (state.actionStatus === "applied" ? "doc-1" : null),
      }));
      return json({ ...detail, pending_actions: actions });
    }
    if (path.includes("/ai/actions/") && path.endsWith("/confirm")) {
      state.actionStatus = "applied";
      return json({ action: { id: "act-1", status: "applied" }, result_document_id: "doc-1" });
    }
    if (path.includes("/ai/actions/") && path.endsWith("/cancel")) {
      state.actionStatus = "cancelled";
      return json({ action: { id: "act-1", status: "cancelled" }, result_document_id: null });
    }
    if (path.includes("/documents?limit=100")) return json(documents);
    return json({ detail: "not mocked" }, 404);
  });
}

function renderView(role: Workspace["role"] = "owner") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <AssistantView userId="user-1" workspace={{ ...workspace, role }} />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

function baseState(overrides: Partial<State> = {}): State {
  return {
    settings: settingsEnabled,
    userSettings,
    credentials: [{ id: "cred-1", provider: "openai" }],
    threads: [],
    requests: [],
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("AssistantView", () => {
  it("explains when AI is disabled, opted out, missing a provider, or viewed by a viewer", async () => {
    let state = baseState({ settings: { ...settingsEnabled, assistant_enabled: false } });
    vi.stubGlobal("fetch", makeFetch(state));
    const first = renderView();
    expect(await screen.findByText("AI assistant is off")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open AI settings" })).toHaveAttribute(
      "href",
      "/app/ws-1/settings#ai",
    );
    first.unmount();

    state = baseState({ userSettings: { ...userSettings, assistant_opt_out: true } });
    vi.stubGlobal("fetch", makeFetch(state));
    const second = renderView();
    expect(await screen.findByText(/opted out of the AI assistant/)).toBeInTheDocument();
    second.unmount();

    state = baseState({ credentials: [] });
    vi.stubGlobal("fetch", makeFetch(state));
    const third = renderView();
    expect(await screen.findByText(/No AI provider credential is configured/)).toBeInTheDocument();
    third.unmount();

    state = baseState();
    vi.stubGlobal("fetch", makeFetch(state));
    renderView("viewer");
    expect(
      await screen.findByText(/available to workspace members with edit access/),
    ).toBeInTheDocument();
  });

  it("sends a question, streams the answer and shows the stored thread with citations", async () => {
    const state = baseState({
      threads: [{ id: "thread-1", title: "What did I write?", created_at: "2026-12-20T10:00:00Z", updated_at: "2026-12-20T10:00:00Z" }],
      threadDetail: {
        id: "thread-1",
        title: "What did I write?",
        created_at: "2026-12-20T10:00:00Z",
        updated_at: "2026-12-20T10:00:00Z",
        messages: [
          { id: "m1", role: "user", mode: "ask", content: "What did I write about tomatoes?", citations: [], created_at: "2026-12-20T10:00:00Z" },
          {
            id: "m2",
            role: "assistant",
            mode: "ask",
            content: "You planned tomatoes along the south wall [1].",
            citations: [{ index: 1, document_id: "doc-1", title: "Garden notes", snippet: "Tomatoes" }],
            provider: "openai",
            model: "gpt-4.1",
            reasoning_effort: null,
            usage_id: "u1",
            created_at: "2026-12-20T10:00:01Z",
          },
        ],
        pending_actions: [],
      },
    });
    vi.stubGlobal("fetch", makeFetch(state));
    const user = userEvent.setup();
    renderView();

    expect(
      await screen.findByText(/Note excerpts are sent to OpenAI/),
    ).toBeInTheDocument();
    expect(await screen.findByLabelText("Provider")).toHaveValue("openai");
    expect(screen.getByLabelText("Model")).toHaveValue("gpt-4.1");
    expect(screen.getByLabelText("Reasoning effort")).toBeDisabled();

    await user.type(
      screen.getByLabelText("Question or request"),
      "What did I write about tomatoes?",
    );
    await user.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() =>
      expect(
        state.requests.some(
          (request) => request.url === "/api/assistant" && request.method === "POST",
        ),
      ).toBe(true),
    );
    const assistantCall = state.requests.find((request) => request.url === "/api/assistant");
    expect(JSON.parse(assistantCall?.body as string)).toEqual({
      workspace_id: "ws-1",
      mode: "ask",
      question: "What did I write about tomatoes?",
      provider: "openai",
      model: "gpt-4.1",
    });

    expect(
      await screen.findByText("You planned tomatoes along the south wall [1]."),
    ).toBeInTheDocument();
    const citation = screen.getByRole("link", { name: "[1] Garden notes" });
    expect(citation).toHaveAttribute("href", "/app/ws-1/doc/doc-1");
    expect(screen.getByText("openai · gpt-4.1")).toBeInTheDocument();
    const threadButton = screen.getByRole("button", { name: "What did I write?" });
    expect(threadButton).toHaveAttribute("aria-pressed", "true");
  });

  it("requires a question before sending", async () => {
    const state = baseState();
    vi.stubGlobal("fetch", makeFetch(state));
    const user = userEvent.setup();
    renderView();
    await screen.findByLabelText("Question or request");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Write a question first.");
    expect(state.requests.some((request) => request.url === "/api/assistant")).toBe(false);
  });

  it("selects model and reasoning effort and sends chat mode", async () => {
    const state = baseState();
    vi.stubGlobal("fetch", makeFetch(state));
    const user = userEvent.setup();
    renderView();
    const modelSelect = await screen.findByLabelText("Model");
    await user.selectOptions(modelSelect, "o4-mini");
    const reasoning = screen.getByLabelText("Reasoning effort");
    expect(reasoning).not.toBeDisabled();
    expect(reasoning).toHaveValue("");
    await user.selectOptions(reasoning, "high");
    await user.click(screen.getByRole("button", { name: "Chat" }));
    await user.type(
      screen.getByLabelText("Question or request"),
      "Create a note about the trip",
    );
    await user.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() =>
      expect(
        state.requests.some((request) => request.url === "/api/assistant"),
      ).toBe(true),
    );
    const call = state.requests.find((request) => request.url === "/api/assistant");
    expect(JSON.parse(call?.body as string)).toMatchObject({
      mode: "chat",
      question: "Create a note about the trip",
      provider: "openai",
      model: "o4-mini",
      reasoning_effort: "high",
    });
  });

  it("summarizes a selected note and requires a note first", async () => {
    const state = baseState({
      threads: [{ id: "thread-1", title: "Summary", created_at: "2026-12-20T10:00:00Z", updated_at: "2026-12-20T10:00:00Z" }],
    });
    vi.stubGlobal("fetch", makeFetch(state));
    const user = userEvent.setup();
    renderView();
    await user.click(await screen.findByRole("button", { name: "Summarize" }));
    expect(
      await screen.findByText(/The selected note will be summarized/),
    ).toBeInTheDocument();
    expect(
      screen.queryByLabelText("Question or request"),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Summarize note" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose a note first.");
    expect(state.requests.some((request) => request.url === "/api/assistant")).toBe(false);

    const noteSelect = await screen.findByLabelText("Note");
    await user.selectOptions(noteSelect, "doc-1");
    await user.click(screen.getByRole("button", { name: "Summarize note" }));
    await waitFor(() =>
      expect(
        state.requests.some((request) => request.url === "/api/assistant"),
      ).toBe(true),
    );
    const call = state.requests.find((request) => request.url === "/api/assistant");
    expect(JSON.parse(call?.body as string)).toMatchObject({
      mode: "summarize",
      document_id: "doc-1",
    });
  });

  it("shows pending actions and confirms or cancels them explicitly", async () => {
    const state = baseState({
      threads: [{ id: "thread-1", title: "Edit draft", created_at: "2026-12-20T10:00:00Z", updated_at: "2026-12-20T10:00:00Z" }],
      threadDetail: {
        id: "thread-1",
        title: "Edit draft",
        created_at: "2026-12-20T10:00:00Z",
        updated_at: "2026-12-20T10:00:00Z",
        messages: [{ id: "m1", role: "assistant", mode: "chat", content: "Proposed changes.", citations: [], created_at: "2026-12-20T10:00:00Z" }],
        pending_actions: [
          {
            id: "act-1",
            thread_id: "thread-1",
            action_type: "update_note",
            target_document_id: "doc-1",
            payload: { document_id: "doc-1", title: "Garden plan", content_text: "New paragraph." },
            preview: {
              action: "update_note",
              document_id: "doc-1",
              document_title: "Garden notes",
              title: { from: "Garden notes", to: "Garden plan" },
              content_changed: true,
              content_before_preview: "Old paragraph.",
              content_after_preview: "New paragraph.",
            },
            status: "pending",
            created_at: "2026-12-20T10:00:01Z",
          },
        ],
      },
    });
    vi.stubGlobal("fetch", makeFetch(state));
    const user = userEvent.setup();
    renderView();

    await user.click(await screen.findByRole("button", { name: "Edit draft" }));
    expect(await screen.findByText("Edit “Garden notes”")).toBeInTheDocument();
    expect(screen.getByText("Title: “Garden notes” → “Garden plan”")).toBeInTheDocument();
    expect(screen.getByText("Old paragraph.")).toBeInTheDocument();
    expect(screen.getByText("New paragraph.")).toBeInTheDocument();
    expect(screen.getByText(/Nothing changes until you confirm/)).toBeInTheDocument();

    const card = screen.getByTestId("assistant-action");
    await user.click(within(card).getByRole("button", { name: "Confirm" }));
    await waitFor(() =>
      expect(
        state.requests.some(
          (request) =>
            request.url.endsWith("/ai/actions/act-1/confirm") &&
            request.method === "POST",
        ),
      ).toBe(true),
    );
    expect(await screen.findByText("Applied")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open note" })).toHaveAttribute(
      "href",
      "/app/ws-1/doc/doc-1",
    );
  });

  it("cancels an action, deletes a thread and starts a new conversation", async () => {
    const state = baseState({
      threads: [{ id: "thread-1", title: "Old thread", created_at: "2026-12-20T10:00:00Z", updated_at: "2026-12-20T10:00:00Z" }],
      threadDetail: {
        id: "thread-1",
        title: "Old thread",
        created_at: "2026-12-20T10:00:00Z",
        updated_at: "2026-12-20T10:00:00Z",
        messages: [],
        pending_actions: [
          {
            id: "act-1",
            thread_id: "thread-1",
            action_type: "create_note",
            target_document_id: null,
            payload: { action_type: "create_note", title: "Trip packing", content_text: "Passport" },
            preview: { action: "create_note", title: "Trip packing", content_chars: 8, content_preview: "Passport" },
            status: "pending",
            created_at: "2026-12-20T10:00:01Z",
          },
        ],
      },
    });
    vi.stubGlobal("fetch", makeFetch(state));
    const user = userEvent.setup();
    renderView();

    await user.click(await screen.findByRole("button", { name: "Old thread" }));
    expect(await screen.findByText("Create note “Trip packing”")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() =>
      expect(
        state.requests.some(
          (request) =>
            request.url.endsWith("/ai/actions/act-1/cancel") &&
            request.method === "POST",
        ),
      ).toBe(true),
    );
    expect(await screen.findByText("Cancelled")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete conversation “Old thread”" }));
    await waitFor(() =>
      expect(
        state.requests.some(
          (request) =>
            request.url.endsWith("/ai/threads/thread-1") &&
            request.method === "DELETE",
        ),
      ).toBe(true),
    );
    await user.click(screen.getByRole("button", { name: "New conversation" }));
    expect(screen.getByRole("button", { name: "New conversation" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
});
