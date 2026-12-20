import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const webRoot = path.resolve(__dirname, "..");

function read(relative: string): string {
  return readFileSync(path.join(webRoot, relative), "utf8");
}

describe("BlockNote shadcn theme tokens", () => {
  it("defines every design token the BlockNote shadcn components reference", () => {
    const css = read("src/app/globals.css");
    const bundle = read("node_modules/@blocknote/shadcn/dist/blocknote-shadcn.js");
    const tokens = new Set<string>();
    const pattern =
      /\b(?:bg|text|border|ring|outline|fill|stroke)-(background|foreground|card|card-foreground|popover|popover-foreground|primary|primary-foreground|secondary|secondary-foreground|muted|muted-foreground|accent|accent-foreground|destructive|destructive-foreground|border|input|ring)(?:\/\d+)?/g;
    for (const match of bundle.matchAll(pattern)) {
      tokens.add(match[1]);
    }
    expect(tokens.has("popover")).toBe(true);
    for (const token of tokens) {
      // Tailwind v4 maps bg-popover to var(--color-popover), text-popover-foreground to var(--color-popover-foreground), etc.
      expect(css, `missing --color-${token} in globals.css`).toContain(`--color-${token}:`);
      expect(css, `missing --${token} in globals.css`).toContain(`--${token}:`);
    }
  });
});
