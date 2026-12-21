import type { LegalContent, LegalSlug } from "@/lib/legal";
import { enLegal } from "./en";
import { esLegal } from "./es";
import { deLegal } from "./de";
import { frLegal } from "./fr";
import { itLegal } from "./it";
import { ptLegal } from "./pt";
import { nlLegal } from "./nl";
import { ukLegal } from "./uk";
import { plLegal } from "./pl";
import { ruLegal } from "./ru";
import type { Locale } from "@/lib/locales";

const CONTENTS: Record<Locale, LegalContent> = {
  en: enLegal,
  es: esLegal,
  de: deLegal,
  fr: frLegal,
  it: itLegal,
  pt: ptLegal,
  nl: nlLegal,
  uk: ukLegal,
  pl: plLegal,
  ru: ruLegal,
};

export function getLegalContent(locale: Locale): LegalContent {
  return CONTENTS[locale] ?? enLegal;
}

export function getLegalDocument(locale: Locale, slug: LegalSlug) {
  return getLegalContent(locale)[slug];
}
