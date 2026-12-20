import { streamText, type ModelMessage } from "ai";
import { createAnthropic } from "@ai-sdk/anthropic";
import { createGoogle } from "@ai-sdk/google";
import { createMistral } from "@ai-sdk/mistral";
import { createOpenAI } from "@ai-sdk/openai";
import { createOpenAICompatible } from "@ai-sdk/openai-compatible";
import {
  problemBody,
  providerFamily,
  reasoningProviderOptions,
  usagePayload,
  type AssistantContextInfo,
  type AssistantStreamInfo,
} from "@/lib/assistant-provider";
import { API_BASE_URL, getServerToken } from "@/lib/server";

export const dynamic = "force-dynamic";

const ALLOWED_MODES = new Set(["ask", "chat", "summarize", "suggest"]);

function problemResponse(status: number, code: string, detail: string): Response {
  return new Response(problemBody(status, code, detail), {
    status,
    headers: { "content-type": "application/problem+json" },
  });
}

function createModel(info: AssistantStreamInfo) {
  const options = { apiKey: info.api_key, baseURL: info.base_url };
  switch (providerFamily(info.provider)) {
    case "openai":
      return createOpenAI(options)(info.model);
    case "anthropic":
      return createAnthropic(options)(info.model);
    case "google":
      return createGoogle(options)(info.model);
    case "mistral":
      return createMistral(options)(info.model);
    case "openai-compatible":
      return createOpenAICompatible({ name: info.provider, ...options })(info.model);
  }
}

interface AssistantRequestBody {
  workspace_id?: unknown;
  mode?: unknown;
  question?: unknown;
  thread_id?: unknown;
  document_id?: unknown;
  selection?: unknown;
  provider?: unknown;
  model?: unknown;
  reasoning_effort?: unknown;
}

function stringOrUndefined(value: unknown): string | undefined {
  return typeof value === "string" && value.trim().length > 0 ? value : undefined;
}

export async function POST(request: Request): Promise<Response> {
  const token = await getServerToken();
  if (!token) {
    return problemResponse(401, "unauthorized", "Sign in to continue");
  }
  let body: AssistantRequestBody;
  try {
    body = (await request.json()) as AssistantRequestBody;
  } catch {
    return problemResponse(400, "invalid-request", "Request body must be JSON");
  }
  const rawWorkspaceId = stringOrUndefined(body.workspace_id);
  const mode = stringOrUndefined(body.mode) ?? "ask";
  if (!rawWorkspaceId) {
    return problemResponse(400, "invalid-request", "workspace_id is required");
  }
  const workspaceId: string = rawWorkspaceId;
  if (!ALLOWED_MODES.has(mode)) {
    return problemResponse(400, "invalid-request", "Unknown assistant mode");
  }
  const contextPayload = {
    mode,
    question: stringOrUndefined(body.question),
    thread_id: stringOrUndefined(body.thread_id),
    document_id: stringOrUndefined(body.document_id),
    selection: stringOrUndefined(body.selection),
    provider: stringOrUndefined(body.provider),
    model: stringOrUndefined(body.model),
    reasoning_effort: stringOrUndefined(body.reasoning_effort),
  };
  const serviceToken = process.env.ASSISTANT_SERVICE_TOKEN;
  if (!serviceToken) {
    return problemResponse(502, "assistant-unavailable", "AI streaming is not configured");
  }

  const authHeaders = {
    authorization: `Bearer ${token}`,
    accept: "application/json",
    "content-type": "application/json",
  };
  let context: AssistantContextInfo;
  try {
    const contextResponse = await fetch(
      `${API_BASE_URL}/v1/workspaces/${encodeURIComponent(workspaceId)}/ai/assistant/context`,
      {
        method: "POST",
        headers: authHeaders,
        body: JSON.stringify(contextPayload),
        cache: "no-store",
      },
    );
    if (!contextResponse.ok) {
      const text = await contextResponse.text();
      return new Response(text || problemBody(contextResponse.status, "assistant-error", "Assistant request failed"), {
        status: contextResponse.status,
        headers: {
          "content-type":
            contextResponse.headers.get("content-type") ?? "application/problem+json",
        },
      });
    }
    context = (await contextResponse.json()) as AssistantContextInfo;
  } catch {
    return problemResponse(503, "upstream-unavailable", "The API is not reachable. Try again.");
  }

  let streamInfo: AssistantStreamInfo;
  try {
    const brokerResponse = await fetch(
      `${API_BASE_URL}/internal/ai/tenants/${encodeURIComponent(workspaceId)}/stream/${encodeURIComponent(context.request_id)}`,
      {
        method: "POST",
        headers: {
          "x-assistant-service-token": serviceToken,
          accept: "application/json",
        },
        cache: "no-store",
      },
    );
    if (!brokerResponse.ok) {
      return problemResponse(502, "assistant-unavailable", "Could not start the AI stream");
    }
    streamInfo = (await brokerResponse.json()) as AssistantStreamInfo;
  } catch {
    return problemResponse(503, "upstream-unavailable", "The API is not reachable. Try again.");
  }

  let model;
  try {
    model = createModel(streamInfo);
  } catch {
    return problemResponse(502, "assistant-unavailable", "Unsupported AI provider");
  }

  const startedAt = Date.now();
  let finalized = false;
  async function finalize(payload: Record<string, unknown>): Promise<void> {
    if (finalized) return;
    finalized = true;
    try {
      await fetch(
        `${API_BASE_URL}/v1/workspaces/${encodeURIComponent(workspaceId)}/ai/assistant/complete`,
        {
          method: "POST",
          headers: authHeaders,
          body: JSON.stringify({ request_id: context.request_id, ...payload }),
          cache: "no-store",
        },
      );
    } catch {
      // The stream already reached the browser; completion will be retried by the next request only.
    }
  }

  try {
    const result = streamText({
      model,
      messages: streamInfo.messages as ModelMessage[],
      maxOutputTokens: streamInfo.max_output_tokens,
      providerOptions: reasoningProviderOptions(
        streamInfo.provider,
        streamInfo.reasoning_effort,
      ) as never,
      onFinish: async (event) => {
        const usage = event.usage ?? event.totalUsage;
        const payload = usagePayload(usage);
        await finalize({
          status: "ok",
          text: event.text,
          ...payload,
          latency_ms: Math.max(0, Date.now() - startedAt),
        });
      },
      onError: async ({ error }) => {
        const message =
          error instanceof Error ? error.message.slice(0, 500) : "Provider stream failed";
        await finalize({
          status: "error",
          text: "",
          error: message,
          latency_ms: Math.max(0, Date.now() - startedAt),
        });
      },
      onAbort: async () => {
        await finalize({
          status: "cancelled",
          text: "",
          latency_ms: Math.max(0, Date.now() - startedAt),
        });
      },
    });
    const streamResponse = result.toTextStreamResponse();
    const headers = new Headers(streamResponse.headers);
    headers.set("cache-control", "no-store");
    headers.set("x-assistant-request-id", context.request_id);
    headers.set("x-assistant-thread-id", context.thread_id);
    headers.set("x-assistant-provider", context.provider);
    headers.set("x-assistant-model", context.model);
    return new Response(streamResponse.body, {
      status: streamResponse.status,
      headers,
    });
  } catch {
    await finalize({
      status: "error",
      text: "",
      error: "Provider request failed",
      latency_ms: Math.max(0, Date.now() - startedAt),
    });
    return problemResponse(502, "provider-unavailable", "The AI provider failed. Try again.");
  }
}
