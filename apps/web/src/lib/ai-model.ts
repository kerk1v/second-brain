import { createAnthropic } from "@ai-sdk/anthropic";
import { createGoogle } from "@ai-sdk/google";
import { createMistral } from "@ai-sdk/mistral";
import { createOpenAI } from "@ai-sdk/openai";
import { createOpenAICompatible } from "@ai-sdk/openai-compatible";
import { providerFamily } from "@/lib/assistant-provider";

export interface ProviderModelInfo {
  provider: string;
  model: string;
  base_url: string;
  api_key: string;
}

export function createProviderModel(info: ProviderModelInfo) {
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
