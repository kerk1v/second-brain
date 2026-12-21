import { generateText } from "ai";
import { MockLanguageModelV4 } from "ai/test";
import { describe, expect, it } from "vitest";
import { splitSystemInstructions } from "@/lib/assistant-provider";

function mockModel() {
  return new MockLanguageModelV4({
    doGenerate: async () => ({
      content: [{ type: "text", text: "A short summary" }],
      finishReason: { unified: "stop", raw: "stop" },
      usage: {
        inputTokens: { total: 12, noCache: 12, cacheRead: 0, cacheWrite: 0 },
        outputTokens: { total: 4, text: 4, reasoning: 0 },
      },
      warnings: [],
    }),
  });
}

describe("AI SDK v7 prompt constraints", () => {
  it("accepts system instructions via the instructions option", async () => {
    const prompt = splitSystemInstructions([
      { role: "system", content: "You are a careful summarizer." },
      { role: "user", content: "<document>\nHello\n</document>" },
    ]);
    const result = await generateText({
      model: mockModel(),
      instructions: prompt.instructions,
      messages: prompt.messages,
    });
    expect(result.text).toBe("A short summary");
  });

  it("rejects system messages inside messages so routes must split them", async () => {
    await expect(
      generateText({
        model: mockModel(),
        messages: [
          { role: "system", content: "system instruction" },
          { role: "user", content: "Hello" },
        ],
      }),
    ).rejects.toMatchObject({ name: "AI_InvalidPromptError" });
  });
});
