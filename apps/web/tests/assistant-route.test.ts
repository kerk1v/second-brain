import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  problemBody,
  providerFamily,
  reasoningProviderOptions,
  splitSystemInstructions,
  usagePayload,
} from "@/lib/assistant-provider";

const mocks = vi.hoisted(() => {
  const token = { value: "user-token" as string | null };
  const streamText = vi.fn();
  const factorial = (name: string) =>
    vi.fn((options: Record<string, unknown>) => (model: string) => ({
      family: name,
      options,
      model,
    }));
  return {
    token,
    streamText,
    createOpenAI: factorial("openai"),
    createAnthropic: factorial("anthropic"),
    createGoogle: factorial("google"),
    createMistral: factorial("mistral"),
    createOpenAICompatible: vi.fn((options: Record<string, unknown>) => (model: string) => ({
      family: "openai-compatible",
      options,
      model,
    })),
  };
});

vi.mock("@/lib/server", () => ({
  API_BASE_URL: "http://api.internal:8000",
  getServerToken: vi.fn(async () => mocks.token.value),
}));
vi.mock("ai", () => ({ streamText: mocks.streamText }));
vi.mock("@ai-sdk/openai", () => ({ createOpenAI: mocks.createOpenAI }));
vi.mock("@ai-sdk/anthropic", () => ({ createAnthropic: mocks.createAnthropic }));
vi.mock("@ai-sdk/google", () => ({ createGoogle: mocks.createGoogle }));
vi.mock("@ai-sdk/mistral", () => ({ createMistral: mocks.createMistral }));
vi.mock("@ai-sdk/openai-compatible", () => ({
  createOpenAICompatible: mocks.createOpenAICompatible,
}));

import { POST } from "@/app/api/assistant/route";

const contextResponse = {
  request_id: "req-1",
  thread_id: "thread-1",
  user_message_id: "msg-1",
  mode: "chat",
  provider: "openai",
  model: "o4-mini",
  reasoning_effort: "high",
  citations: [],
  budget: {},
};

const streamInfo = {
  request_id: "req-1",
  provider: "openai",
  model: "o4-mini",
  reasoning_effort: "high",
  base_url: "https://api.openai.com/v1",
  api_key: "secret-provider-key",
  messages: [
    { role: "system", content: "system instructions" },
    { role: "user", content: "Question?" },
  ],
  mode: "chat",
  max_output_tokens: 1200,
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function requestWith(body: unknown): Request {
  return { json: async () => body } as unknown as Request;
}

interface FetchCall {
  url: string;
  init?: RequestInit;
}

function installFetch(options: { context?: Response; broker?: Response } = {}) {
  const calls: FetchCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.endsWith("/ai/assistant/context")) {
        return options.context ?? jsonResponse(contextResponse);
      }
      if (url.includes("/internal/ai/tenants/")) {
        return options.broker ?? jsonResponse(streamInfo);
      }
      if (url.endsWith("/ai/assistant/complete")) {
        return jsonResponse({ thread_id: "thread-1", content: "done" });
      }
      return jsonResponse({ detail: "not mocked" }, 404);
    }),
  );
  return calls;
}

beforeEach(() => {
  mocks.token.value = "user-token";
  process.env.ASSISTANT_SERVICE_TOKEN = "service-token";
  vi.clearAllMocks();
});

afterEach(() => {
  vi.unstubAllGlobals();
  delete process.env.ASSISTANT_SERVICE_TOKEN;
});

describe("assistant provider helpers", () => {
  it("maps providers to families and reasoning options", () => {
    expect(providerFamily("openai")).toBe("openai");
    expect(providerFamily("anthropic")).toBe("anthropic");
    expect(providerFamily("google")).toBe("google");
    expect(providerFamily("mistral")).toBe("mistral");
    expect(providerFamily("deepseek")).toBe("openai-compatible");
    expect(providerFamily("openrouter")).toBe("openai-compatible");
    expect(() => providerFamily("nope")).toThrow();

    expect(reasoningProviderOptions("openai", "high")).toEqual({
      openai: { reasoningEffort: "high" },
    });
    expect(reasoningProviderOptions("openai", "none")).toBeUndefined();
    expect(reasoningProviderOptions("openai", null)).toBeUndefined();
    expect(reasoningProviderOptions("anthropic", "medium")).toEqual({
      anthropic: { thinking: { type: "enabled", budgetTokens: 4096 } },
    });
    expect(reasoningProviderOptions("google", "low")).toEqual({
      google: { thinkingConfig: { thinkingBudget: 1024 } },
    });
    expect(reasoningProviderOptions("mistral", "high")).toEqual({
      mistral: { reasoningEffort: "high" },
    });
    expect(reasoningProviderOptions("deepseek", "medium")).toEqual({
      deepseek: { reasoningEffort: "medium" },
    });
  });

  it("splits system messages into instructions for AI SDK v7", () => {
    expect(
      splitSystemInstructions([
        { role: "system", content: "first instruction" },
        { role: "system", content: "  " },
        { role: "user", content: "Question?" },
        { role: "assistant", content: "Earlier answer" },
        { role: "system", content: "second instruction" },
      ]),
    ).toEqual({
      instructions: "first instruction\n\nsecond instruction",
      messages: [
        { role: "user", content: "Question?" },
        { role: "assistant", content: "Earlier answer" },
      ],
    });
    expect(splitSystemInstructions([{ role: "user", content: "Hi" }])).toEqual({
      instructions: undefined,
      messages: [{ role: "user", content: "Hi" }],
    });
  });

  it("normalises usage metadata and estimates when missing", () => {
    expect(usagePayload(undefined)).toEqual({
      usage_reported: false,
      input_tokens: 0,
      output_tokens: 0,
      cached_input_tokens: 0,
      reasoning_tokens: 0,
    });
    expect(
      usagePayload({
        inputTokens: 120,
        outputTokens: 30,
        inputTokenDetails: { cacheReadTokens: 20 },
        outputTokenDetails: { reasoningTokens: 7 },
      }),
    ).toEqual({
      usage_reported: true,
      input_tokens: 120,
      output_tokens: 30,
      cached_input_tokens: 20,
      reasoning_tokens: 7,
    });
    expect(usagePayload({ inputTokens: undefined, outputTokens: undefined })).toMatchObject({
      usage_reported: false,
    });
    expect(JSON.parse(problemBody(429, "ai-rate-limited", "slow down"))).toMatchObject({
      type: "urn:secondbrain:problem:ai-rate-limited",
      status: 429,
      detail: "slow down",
    });
  });
});

describe("POST /api/assistant", () => {
  it("requires a signed-in user and a configured service token", async () => {
    mocks.token.value = null;
    const unauth = await POST(requestWith({ workspace_id: "ws-1" }));
    expect(unauth.status).toBe(401);

    mocks.token.value = "user-token";
    delete process.env.ASSISTANT_SERVICE_TOKEN;
    const noService = await POST(requestWith({ workspace_id: "ws-1" }));
    expect(noService.status).toBe(502);
    expect((await noService.json()).detail).toContain("not configured");
  });

  it("validates the request body", async () => {
    const missing = await POST(requestWith({ mode: "ask" }));
    expect(missing.status).toBe(400);
    const badMode = await POST(requestWith({ workspace_id: "ws-1", mode: "hack" }));
    expect(badMode.status).toBe(400);
  });

  it("relays backend context errors", async () => {
    installFetch({
      context: jsonResponse(
        {
          type: "urn:secondbrain:problem:ai-budget-exceeded",
          title: "AI budget exceeded",
          status: 429,
          detail: "The workspace monthly AI budget has been reached",
        },
        429,
      ),
    });
    const response = await POST(
      requestWith({ workspace_id: "ws-1", mode: "ask", question: "hi" }),
    );
    expect(response.status).toBe(429);
    expect((await response.json()).type).toContain("ai-budget-exceeded");
    expect(mocks.streamText).not.toHaveBeenCalled();
  });

  it("streams with the resolved model and finalises usage once", async () => {
    const calls = installFetch();
    let captured: Record<string, unknown> = {};
    mocks.streamText.mockImplementation((options: Record<string, unknown>) => {
      captured = options;
      return {
        toTextStreamResponse: () =>
          new Response("Hello [1]", {
            status: 200,
            headers: { "content-type": "text/plain; charset=utf-8" },
          }),
      };
    });

    const response = await POST(
      requestWith({
        workspace_id: "ws-1",
        mode: "chat",
        question: "What did I write?",
        provider: "openai",
        model: "o4-mini",
        reasoning_effort: "high",
      }),
    );
    expect(response.status).toBe(200);
    expect(response.headers.get("x-assistant-request-id")).toBe("req-1");
    expect(response.headers.get("x-assistant-thread-id")).toBe("thread-1");
    expect(response.headers.get("x-assistant-provider")).toBe("openai");
    expect(response.headers.get("x-assistant-model")).toBe("o4-mini");
    expect(await response.text()).toBe("Hello [1]");

    const contextCall = calls.find((call) => call.url.endsWith("/ai/assistant/context"));
    expect(contextCall?.url).toBe("http://api.internal:8000/v1/workspaces/ws-1/ai/assistant/context");
    expect((contextCall?.init?.headers as Record<string, string>).authorization).toBe(
      "Bearer user-token",
    );
    expect(JSON.parse(contextCall?.init?.body as string)).toEqual({
      mode: "chat",
      question: "What did I write?",
      provider: "openai",
      model: "o4-mini",
      reasoning_effort: "high",
    });

    const brokerCall = calls.find((call) => call.url.includes("/internal/ai/tenants/ws-1/stream/req-1"));
    expect(brokerCall?.url).toBe(
      "http://api.internal:8000/internal/ai/tenants/ws-1/stream/req-1",
    );
    expect((brokerCall?.init?.headers as Record<string, string>)["x-assistant-service-token"]).toBe(
      "service-token",
    );

    expect(mocks.createOpenAI).toHaveBeenCalledWith({
      apiKey: "secret-provider-key",
      baseURL: "https://api.openai.com/v1",
    });
    expect((captured.model as { family: string; model: string }).family).toBe("openai");
    expect((captured.model as { model: string }).model).toBe("o4-mini");
    expect(captured.instructions).toBe("system instructions");
    expect(captured.messages).toEqual([
      { role: "user", content: "Question?" },
    ]);
    expect(
      (captured.messages as Array<{ role: string }>).some(
        (message) => message.role === "system",
      ),
    ).toBe(false);
    expect(captured.maxOutputTokens).toBe(1200);
    expect(captured.providerOptions).toEqual({ openai: { reasoningEffort: "high" } });

    const onFinish = captured.onFinish as (event: unknown) => Promise<void>;
    const event = {
      text: "Hello [1]",
      usage: {
        inputTokens: 120,
        outputTokens: 14,
        inputTokenDetails: { cacheReadTokens: 20 },
        outputTokenDetails: { reasoningTokens: 3 },
      },
    };
    await onFinish(event);
    await onFinish(event);
    const completeCalls = calls.filter((call) => call.url.endsWith("/ai/assistant/complete"));
    expect(completeCalls).toHaveLength(1);
    const completeBody = JSON.parse(completeCalls[0].init?.body as string);
    expect(completeBody).toMatchObject({
      request_id: "req-1",
      status: "ok",
      text: "Hello [1]",
      usage_reported: true,
      input_tokens: 120,
      output_tokens: 14,
      cached_input_tokens: 20,
      reasoning_tokens: 3,
    });
    expect(typeof completeBody.latency_ms).toBe("number");
    expect((completeCalls[0].init?.headers as Record<string, string>).authorization).toBe(
      "Bearer user-token",
    );
  });

  it.each([
    ["google", "gemini-2.5-pro", "low"],
    ["anthropic", "claude-sonnet-4-5", "medium"],
    ["mistral", "magistral-medium-latest", "high"],
    ["deepseek", "deepseek-reasoner", "high"],
    ["openrouter", "anthropic/claude-sonnet-4.5", "medium"],
  ] as const)("builds a %s model from the broker response", async (provider, model, effort) => {
    installFetch({
      broker: jsonResponse({
        ...streamInfo,
        provider,
        model,
        reasoning_effort: effort,
      }),
    });
    mocks.streamText.mockImplementation(() => ({
      toTextStreamResponse: () => new Response("ok", { status: 200 }),
    }));
    const response = await POST(
      requestWith({ workspace_id: "ws-1", mode: "ask", question: "hi" }),
    );
    expect(response.status).toBe(200);
    const options = mocks.streamText.mock.calls[0][0] as Record<string, unknown>;
    expect((options.model as { family: string }).family).toBe(
      provider === "deepseek" || provider === "openrouter" ? "openai-compatible" : provider,
    );
  });

  it("records provider errors and refuses unsupported providers", async () => {
    const calls = installFetch();
    let captured: Record<string, unknown> = {};
    mocks.streamText.mockImplementation((options: Record<string, unknown>) => {
      captured = options;
      return {
        toTextStreamResponse: () => new Response("partial", { status: 200 }),
      };
    });
    const response = await POST(
      requestWith({ workspace_id: "ws-1", mode: "ask", question: "hi" }),
    );
    expect(response.status).toBe(200);
    const onError = captured.onError as (event: { error: unknown }) => Promise<void>;
    await onError({ error: new Error("provider exploded") });
    const completeCall = calls.find((call) => call.url.endsWith("/ai/assistant/complete"));
    expect(JSON.parse(completeCall?.init?.body as string)).toMatchObject({
      request_id: "req-1",
      status: "error",
      error: "provider exploded",
    });

    vi.unstubAllGlobals();
    installFetch({
      broker: jsonResponse({ ...streamInfo, provider: "mystery" }),
    });
    const unsupported = await POST(
      requestWith({ workspace_id: "ws-1", mode: "ask", question: "hi" }),
    );
    expect(unsupported.status).toBe(502);
  });
});
