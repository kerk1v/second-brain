import type { MessageKey } from "@/lib/messages/en";

export const THEME_IDS = [
  "quiet-rail",
  "spotlight",
  "command-deck",
  "triage-desk",
] as const;

export type ThemeId = (typeof THEME_IDS)[number];

export const DEFAULT_THEME: ThemeId = "quiet-rail";

export interface ThemeMeta {
  id: ThemeId;
  nameKey: MessageKey;
  taglineKey: MessageKey;
  descriptionKey: MessageKey;
}

export const THEMES: ThemeMeta[] = [
  {
    id: "quiet-rail",
    nameKey: "theme.quietRail.name",
    taglineKey: "theme.quietRail.tagline",
    descriptionKey: "theme.quietRail.description",
  },
  {
    id: "spotlight",
    nameKey: "theme.spotlight.name",
    taglineKey: "theme.spotlight.tagline",
    descriptionKey: "theme.spotlight.description",
  },
  {
    id: "command-deck",
    nameKey: "theme.commandDeck.name",
    taglineKey: "theme.commandDeck.tagline",
    descriptionKey: "theme.commandDeck.description",
  },
  {
    id: "triage-desk",
    nameKey: "theme.triageDesk.name",
    taglineKey: "theme.triageDesk.tagline",
    descriptionKey: "theme.triageDesk.description",
  },
];

export function isThemeId(value: unknown): value is ThemeId {
  return typeof value === "string" && (THEME_IDS as readonly string[]).includes(value);
}

export function resolveTheme(value: unknown): ThemeId {
  return isThemeId(value) ? value : DEFAULT_THEME;
}

export function themeMeta(id: ThemeId): ThemeMeta {
  return THEMES.find((theme) => theme.id === id) ?? THEMES[0];
}
