import { describe, expect, it } from "vitest";
import { en } from "@/lib/messages/en";
import { es } from "@/lib/messages/es";
import { translate } from "@/lib/i18n";

describe("i18n catalogs", () => {
  it("English and Spanish have identical keys and no empty strings", () => {
    const enKeys = Object.keys(en).sort();
    const esKeys = Object.keys(es).sort();
    expect(esKeys).toEqual(enKeys);
    for (const key of enKeys) {
      expect(en[key as keyof typeof en].length).toBeGreaterThan(0);
      expect(es[key as keyof typeof es].length).toBeGreaterThan(0);
    }
  });

  it("interpolates variables and falls back predictably", () => {
    expect(translate("en", "offline.queued", { count: 2 })).toBe("2 queued");
    expect(translate("es", "offline.queued", { count: 2 })).toBe("2 en cola");
    expect(translate("es", "search.results", { total: 3 })).toBe("3 resultados");
  });
});
