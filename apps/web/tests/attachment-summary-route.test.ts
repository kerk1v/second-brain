import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => {
  const token = { value: "user-token" as string | null };
  const generateText = vi.fn();
  const factorial = (name: string) =>
    vi.fn((options: Record<string, unknown>) => (model: string) => ({
      family: name,
      options,
      model,
    }));
  return {
    token,
    generateText,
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
vi.mock("ai", () => ({ generateText: mocks.generateText }));
vi.mock("@ai-sdk/openai", () => ({ createOpenAI: mocks.createOpenAI }));
vi.mock("@ai-sdk/anthropic", () => ({ createAnthropic: mocks.createAnthropic }));
vi.mock("@ai-sdk/google", () => ({ createGoogle: mocks.createGoogle }));
vi.mock("@ai-sdk/mistral", () => ({ createMistral: mocks.createMistral }));
vi.mock("@ai-sdk/openai-compatible", () => ({
  createOpenAICompatible: mocks.createOpenAICompatible,
}));

import { POST } from "@/app/api/attachments/summary/route";

const prepared = {
  request_id: "req-1",
  attachment_id: "att-1",
  provider: "openai",
  model: "gpt-4.1",
  reasoning_effort: null,
  truncated: false,
};

const streamInfo = {
  request_id: "req-1",
  provider: "openai",
  model: "gpt-4.1",
  reasoning_effort: null,
  base_url: "https://api.openai.com/v1",
  api_key: "secret-provider-key",
  messages: [
    { role: "system", content: "system instructions" },
    { role: "user", content: "<document>text</document>" },
  ],
  mode: "summarize",
  max_output_tokens: 1200,
};

const attachment = {
  id: "att-1",
  filename: "report.pdf",
  summary: "A short summary",
  summary_status: "ready",
  summary_provider: "openai",
  summary_model: "gpt-4.1",
  summarizable: true,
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

function installFetch(
  options: { prepare?: Response; broker?: Response; complete?: Response } = {},
) {
  const calls: FetchCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.endsWith("/attachments/att-1/summary")) {
        return options.prepare ?? jsonResponse(prepared, 201);
      }
      if (url.includes("/internal/ai/tenants/")) {
        return options.broker ?? jsonResponse(streamInfo);
      }
      if (url.endsWith("/attachments/att-1/summary/complete")) {
        return options.complete ?? jsonResponse({ attachment, status: "ok" });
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

describe("POST /api/attachments/summary", () => {
  it("requires a signed-in user and valid body", async () => {
    mocks.token.value = null;
    expect((await POST(requestWith({ workspace_id: "ws-1", attachment_id: "att-1" }))).status).toBe(401);

    mocks.token.value = "user-token";
    expect((await POST(requestWith({ workspace_id: "ws-1" }))).status).toBe(400);
    delete process.env.ASSISTANT_SERVICE_TOKEN;
    expect((await POST(requestWith({ workspace_id: "ws-1", attachment_id: "att-1" }))).status).toBe(502);
  });

  it("relays backend denials without calling the provider", async () => {
    installFetch({
      prepare: jsonResponse(
        {
          type: "urn:secondbrain:problem:ai-assistant-disabled",
          title: "AI features are not enabled",
          status: 403,
          detail: "AI features are not enabled in this workspace",
        },
        403,
      ),
    });
    const response = await POST(requestWith({ workspace_id: "ws-1", attachment_id: "att-1" }));
    expect(response.status).toBe(403);
    expect((await response.json()).type).toContain("ai-assistant-disabled");
    expect(mocks.generateText).not.toHaveBeenCalled();
  });

  it("summarizes with the resolved provider model and finalizes usage", async () => {
    const calls = installFetch();
    let captured: Record<string, unknown> = {};
    mocks.generateText.mockImplementation(async (options: Record<string, unknown>) => {
      captured = options;
      return {
        text: "A short summary",
        usage: {
          inputTokens: 120,
          outputTokens: 30,
          inputTokenDetails: { cacheReadTokens: 10 },
          outputTokenDetails: { reasoningTokens: 0 },
        },
      };
    });

    const response = await POST(
      requestWith({ workspace_id: "ws-1", attachment_id: "att-1" }),
    );
    expect(response.status).toBe(200);
    expect((await response.json()).attachment.summary).toBe("A short summary");

    expect(captured.model).toMatchObject({
      family: "openai",
      model: "gpt-4.1",
      options: { apiKey: "secret-provider-key", baseURL: "https://api.openai.com/v1" },
    });
    expect(captured.instructions).toBe("system instructions");
    expect(captured.messages).toEqual([
      { role: "user", content: "<document>text</document>" },
    ]);
    expect(
      (captured.messages as Array<{ role: string }>).some(
        (message) => message.role === "system",
      ),
    ).toBe(false);
    expect(captured.maxOutputTokens).toBe(1200);

    const prepareCall = calls.find((call) => call.url.endsWith("/attachments/att-1/summary"));
    expect(prepareCall?.url).toBe(
      "http://api.internal:8000/v1/workspaces/ws-1/attachments/att-1/summary",
    );
    expect((prepareCall?.init?.headers as Record<string, string>).authorization).toBe(
      "Bearer user-token",
    );
    const brokerCall = calls.find((call) =>
      call.url.includes("/internal/ai/tenants/ws-1/attachment-summary/req-1"),
    );
    expect((brokerCall?.init?.headers as Record<string, string>)["x-assistant-service-token"]).toBe(
      "service-token",
    );
    const completeCall = calls.find((call) =>
      call.url.endsWith("/attachments/att-1/summary/complete"),
    );
    const completeBody = JSON.parse((completeCall?.init?.body as string) ?? "{}");
    expect(completeBody).toMatchObject({
      request_id: "req-1",
      status: "ok",
      text: "A short summary",
      usage_reported: true,
      input_tokens: 120,
      output_tokens: 30,
      cached_input_tokens: 10,
      reasoning_tokens: 0,
    });
    expect(typeof completeBody.latency_ms).toBe("number");
  });

  it("records a failed completion and returns an error problem when the provider fails", async () => {
    const calls = installFetch();
    mocks.generateText.mockRejectedValue(new Error("provider down"));

    const response = await POST(
      requestWith({ workspace_id: "ws-1", attachment_id: "att-1" }),
    );
    expect(response.status).toBe(502);
    expect((await response.json()).type).toContain("summary-failed");
    const completeCall = calls.find((call) =>
      call.url.endsWith("/attachments/att-1/summary/complete"),
    );
    const completeBody = JSON.parse((completeCall?.init?.body as string) ?? "{}");
    expect(completeBody).toMatchObject({
      request_id: "req-1",
      status: "error",
      text: "",
      error: "provider down",
    });
  });
});
