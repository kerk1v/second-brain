export const LOCALE_IDS = [
  "en",
  "es",
  "de",
  "fr",
  "it",
  "pt",
  "nl",
  "uk",
  "pl",
  "ru",
] as const;

export type Locale = (typeof LOCALE_IDS)[number];

export const LOCALE_NAMES: Record<Locale, string> = {
  en: "English",
  es: "Español",
  de: "Deutsch",
  fr: "Français",
  it: "Italiano",
  pt: "Português",
  nl: "Nederlands",
  uk: "Українська",
  pl: "Polski",
  ru: "Русский",
};

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALE_IDS as readonly string[]).includes(value);
}
