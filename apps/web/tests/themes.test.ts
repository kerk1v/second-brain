import { describe, expect, it } from "vitest";
import { MOCKUPS } from "@/components/mockups/mockup-meta";
import { DEFAULT_THEME, THEME_IDS, THEMES, isThemeId, resolveTheme } from "@/lib/themes";
import { en } from "@/lib/messages/en";
import { es } from "@/lib/messages/es";

describe("themes", () => {
  it("defines the four mockup themes with Quiet Rail as default", () => {
    expect(THEME_IDS).toEqual([
      "quiet-rail",
      "spotlight",
      "command-deck",
      "triage-desk",
    ]);
    expect(DEFAULT_THEME).toBe("quiet-rail");
    expect(THEMES.map((theme) => theme.id)).toEqual([...THEME_IDS]);
    expect(THEMES.filter((theme) => theme.id === DEFAULT_THEME)).toHaveLength(1);
    expect(new Set(MOCKUPS.map((item) => item.id))).toEqual(new Set(THEME_IDS));
  });

  it("falls back to Quiet Rail for unknown or missing values", () => {
    expect(resolveTheme("spotlight")).toBe("spotlight");
    expect(resolveTheme("command-deck")).toBe("command-deck");
    expect(resolveTheme("triage-desk")).toBe("triage-desk");
    expect(resolveTheme("neon-rain")).toBe("quiet-rail");
    expect(resolveTheme(undefined)).toBe("quiet-rail");
    expect(resolveTheme(null)).toBe("quiet-rail");
    expect(resolveTheme(42)).toBe("quiet-rail");
    expect(isThemeId("quiet-rail")).toBe(true);
    expect(isThemeId("nope")).toBe(false);
  });

  it("has name, tagline and description strings in both languages", () => {
    for (const theme of THEMES) {
      for (const key of [theme.nameKey, theme.taglineKey, theme.descriptionKey]) {
        expect(en[key as keyof typeof en]?.length).toBeGreaterThan(0);
        expect(es[key as keyof typeof es]?.length).toBeGreaterThan(0);
      }
    }
  });
});
