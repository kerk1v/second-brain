export interface AssistantMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

export interface AssistantPromptMessage {
  role: "user" | "assistant";
  content: string;
}

/**
 * AI SDK v7 rejects system messages inside `messages`/`prompt` and expects
 * them in the top-level `instructions` option instead. Split the
 * provider-neutral prompt built by the API into instructions and messages.
 */
export function splitSystemInstructions(messages: AssistantMessage[]): {
  instructions: string | undefined;
  messages: AssistantPromptMessage[];
} {
  const systemParts: string[] = [];
  const rest: AssistantPromptMessage[] = [];
  for (const message of messages) {
    if (message.role === "system") {
      const content = message.content.trim();
      if (content) systemParts.push(content);
    } else {
      rest.push({ role: message.role, content: message.content });
    }
  }
  return {
    instructions: systemParts.length > 0 ? systemParts.join("\n\n") : undefined,
    messages: rest,
  };
}

export interface AssistantStreamInfo {
  request_id: string;
  provider: string;
  model: string;
  reasoning_effort: string | null;
  base_url: string;
  api_key: string;
  messages: AssistantMessage[];
  mode: string;
  max_output_tokens: number;
}

export interface AssistantContextInfo {
  request_id: string;
  thread_id: string;
  user_message_id: string;
  mode: string;
  provider: string;
  model: string;
  reasoning_effort: string | null;
  citations: Array<{ index: number; document_id: string; title: string; snippet: string }>;
  budget: Record<string, unknown>;
}

export type ProviderFamily =
  | "openai"
  | "anthropic"
  | "google"
  | "mistral"
  | "openai-compatible";

export function providerFamily(provider: string): ProviderFamily {
  switch (provider) {
    case "openai":
      return "openai";
    case "anthropic":
      return "anthropic";
    case "google":
      return "google";
    case "mistral":
      return "mistral";
    case "deepseek":
    case "openrouter":
      return "openai-compatible";
    default:
      throw new Error(`Unsupported provider ${provider}`);
  }
}

const THINKING_BUDGETS: Record<string, number> = {
  minimal: 1024,
  low: 1024,
  medium: 4096,
  high: 8192,
};

export function reasoningProviderOptions(
  provider: string,
  effort: string | null | undefined,
): Record<string, Record<string, unknown>> | undefined {
  if (!effort || effort === "none") return undefined;
  switch (providerFamily(provider)) {
    case "openai":
      return { openai: { reasoningEffort: effort } };
    case "anthropic": {
      const budget = THINKING_BUDGETS[effort];
      if (!budget) return undefined;
      return { anthropic: { thinking: { type: "enabled", budgetTokens: budget } } };
    }
    case "google": {
      const budget = THINKING_BUDGETS[effort];
      if (!budget) return undefined;
      return { google: { thinkingConfig: { thinkingBudget: budget } } };
    }
    case "mistral":
      return { mistral: { reasoningEffort: effort } };
    case "openai-compatible":
      return { [provider]: { reasoningEffort: effort } };
  }
}

export interface StreamUsageLike {
  inputTokens?: number | null;
  outputTokens?: number | null;
  inputTokenDetails?: { cacheReadTokens?: number | null } | null;
  outputTokenDetails?: { reasoningTokens?: number | null } | null;
}

export interface CompletionUsagePayload {
  usage_reported: boolean;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  reasoning_tokens: number;
}

function toInt(value: number | null | undefined): number {
  return typeof value === "number" && Number.isFinite(value) && value > 0
    ? Math.round(value)
    : 0;
}

export function usagePayload(usage: StreamUsageLike | null | undefined): CompletionUsagePayload {
  if (!usage) {
    return {
      usage_reported: false,
      input_tokens: 0,
      output_tokens: 0,
      cached_input_tokens: 0,
      reasoning_tokens: 0,
    };
  }
  const input = toInt(usage.inputTokens);
  const output = toInt(usage.outputTokens);
  const reported =
    typeof usage.inputTokens === "number" || typeof usage.outputTokens === "number";
  return {
    usage_reported: reported,
    input_tokens: input,
    output_tokens: output,
    cached_input_tokens: toInt(usage.inputTokenDetails?.cacheReadTokens),
    reasoning_tokens: toInt(usage.outputTokenDetails?.reasoningTokens),
  };
}

export function problemBody(status: number, code: string, detail: string): string {
  return JSON.stringify({
    type: `urn:secondbrain:problem:${code}`,
    title: code.replace(/-/g, " ").replace(/^./, (c) => c.toUpperCase()),
    status,
    detail,
  });
}
