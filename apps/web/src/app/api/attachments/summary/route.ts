import { generateText, type ModelMessage } from "ai";
import { createProviderModel } from "@/lib/ai-model";
import {
  problemBody,
  reasoningProviderOptions,
  splitSystemInstructions,
  usagePayload,
  type AssistantStreamInfo,
} from "@/lib/assistant-provider";
import { API_BASE_URL, getServerToken } from "@/lib/server";

export const dynamic = "force-dynamic";

function problemResponse(status: number, code: string, detail: string): Response {
  return new Response(problemBody(status, code, detail), {
    status,
    headers: { "content-type": "application/problem+json" },
  });
}

function stringOrUndefined(value: unknown): string | undefined {
  return typeof value === "string" && value.trim().length > 0 ? value : undefined;
}

interface SummaryRequestBody {
  workspace_id?: unknown;
  attachment_id?: unknown;
  provider?: unknown;
  model?: unknown;
  reasoning_effort?: unknown;
}

interface SummaryPrepareInfo {
  request_id: string;
  provider: string;
  model: string;
  reasoning_effort: string | null;
}

export async function POST(request: Request): Promise<Response> {
  const token = await getServerToken();
  if (!token) {
    return problemResponse(401, "unauthorized", "Sign in to continue");
  }
  let body: SummaryRequestBody;
  try {
    body = (await request.json()) as SummaryRequestBody;
  } catch {
    return problemResponse(400, "invalid-request", "Request body must be JSON");
  }
  const workspaceId = stringOrUndefined(body.workspace_id);
  const attachmentId = stringOrUndefined(body.attachment_id);
  if (!workspaceId || !attachmentId) {
    return problemResponse(
      400,
      "invalid-request",
      "workspace_id and attachment_id are required",
    );
  }
  const serviceToken = process.env.ASSISTANT_SERVICE_TOKEN;
  if (!serviceToken) {
    return problemResponse(502, "assistant-unavailable", "AI requests are not configured");
  }

  const authHeaders = {
    authorization: `Bearer ${token}`,
    accept: "application/json",
    "content-type": "application/json",
  };
  const attachmentUrl = `${API_BASE_URL}/v1/workspaces/${encodeURIComponent(workspaceId)}/attachments/${encodeURIComponent(attachmentId)}`;

  let prepared: SummaryPrepareInfo;
  try {
    const prepareResponse = await fetch(`${attachmentUrl}/summary`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        provider: stringOrUndefined(body.provider),
        model: stringOrUndefined(body.model),
        reasoning_effort: stringOrUndefined(body.reasoning_effort),
      }),
      cache: "no-store",
    });
    if (!prepareResponse.ok) {
      const text = await prepareResponse.text();
      return new Response(
        text ||
          problemBody(prepareResponse.status, "summary-error", "Summary request failed"),
        {
          status: prepareResponse.status,
          headers: {
            "content-type":
              prepareResponse.headers.get("content-type") ?? "application/problem+json",
          },
        },
      );
    }
    prepared = (await prepareResponse.json()) as SummaryPrepareInfo;
  } catch {
    return problemResponse(503, "upstream-unavailable", "The API is not reachable. Try again.");
  }

  let streamInfo: AssistantStreamInfo;
  try {
    const brokerResponse = await fetch(
      `${API_BASE_URL}/internal/ai/tenants/${encodeURIComponent(workspaceId)}/attachment-summary/${encodeURIComponent(prepared.request_id)}`,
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
      return problemResponse(502, "assistant-unavailable", "Could not start the AI request");
    }
    streamInfo = (await brokerResponse.json()) as AssistantStreamInfo;
  } catch {
    return problemResponse(503, "upstream-unavailable", "The API is not reachable. Try again.");
  }

  let model;
  try {
    model = createProviderModel(streamInfo);
  } catch {
    return problemResponse(502, "assistant-unavailable", "Unsupported AI provider");
  }

  const startedAt = Date.now();
  async function finalize(payload: Record<string, unknown>): Promise<Response> {
    try {
      const response = await fetch(`${attachmentUrl}/summary/complete`, {
        method: "POST",
        headers: authHeaders,
        body: JSON.stringify({ request_id: prepared.request_id, ...payload }),
        cache: "no-store",
      });
      if (!response.ok) {
        return problemResponse(502, "summary-failed", "Could not save the summary");
      }
      return new Response(await response.text(), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    } catch {
      return problemResponse(503, "upstream-unavailable", "The API is not reachable. Try again.");
    }
  }

  try {
    const prompt = splitSystemInstructions(streamInfo.messages);
    const result = await generateText({
      model,
      instructions: prompt.instructions,
      messages: prompt.messages as ModelMessage[],
      maxOutputTokens: streamInfo.max_output_tokens,
      providerOptions: reasoningProviderOptions(
        streamInfo.provider,
        streamInfo.reasoning_effort,
      ) as never,
    });
    const usage = usagePayload(result.usage);
    return await finalize({
      status: "ok",
      text: result.text,
      ...usage,
      latency_ms: Math.max(0, Date.now() - startedAt),
    });
  } catch (error) {
    const message =
      error instanceof Error ? error.message.slice(0, 500) : "Provider request failed";
    await finalize({
      status: "error",
      text: "",
      error: message,
      latency_ms: Math.max(0, Date.now() - startedAt),
    });
    return problemResponse(502, "summary-failed", message);
  }
}
