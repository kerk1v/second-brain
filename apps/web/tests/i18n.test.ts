import { describe, expect, it } from "vitest";
import { en } from "@/lib/messages/en";
import { es } from "@/lib/messages/es";
import { de } from "@/lib/messages/de";
import { fr } from "@/lib/messages/fr";
import { it as itMessages } from "@/lib/messages/it";
import { pt } from "@/lib/messages/pt";
import { nl } from "@/lib/messages/nl";
import { uk } from "@/lib/messages/uk";
import { pl } from "@/lib/messages/pl";
import { ru } from "@/lib/messages/ru";
import { translate } from "@/lib/i18n";
import type { Locale } from "@/lib/locales";

const CATALOGS: Record<Locale, Record<string, string>> = {
  en,
  es,
  de,
  fr,
  it: itMessages,
  pt,
  nl,
  uk,
  pl,
  ru,
};

function placeholders(value: string): string[] {
  return Array.from(new Set(value.match(/\{[a-zA-Z]+\}/g) ?? [])).sort();
}

describe("i18n catalogs", () => {
  it("every locale has identical keys, no empty strings and matching placeholders", () => {
    const enKeys = Object.keys(en).sort();
    for (const [locale, catalog] of Object.entries(CATALOGS)) {
      const keys = Object.keys(catalog).sort();
      expect(keys, `${locale} keys`).toEqual(enKeys);
      for (const key of enKeys) {
        expect(catalog[key].length, `${locale} ${key}`).toBeGreaterThan(0);
        expect(placeholders(catalog[key]), `${locale} ${key} placeholders`).toEqual(
          placeholders(en[key as keyof typeof en]),
        );
      }
    }
  });

  it("interpolates variables and falls back predictably", () => {
    expect(translate("en", "offline.queued", { count: 2 })).toBe("2 queued");
    expect(translate("es", "offline.queued", { count: 2 })).toBe("2 en cola");
    expect(translate("es", "search.results", { total: 3 })).toBe("3 resultados");
    expect(translate("de", "offline.queued", { count: 2 })).toBe("2 in Warteschlange");
    expect(translate("ru", "search.results", { total: 3 })).toBe("3 результатов");
  });
});
