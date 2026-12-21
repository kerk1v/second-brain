export const LEGAL_INFO = {
  operator: "Volker Kerkhoff",
  responsible: "Volker Kerkhoff",
  contactEmail: "volker@kerkhoff.es",
  repositoryUrl: "https://github.com/kerk1v/second-brain",
  license: "MIT",
  updated: "2026-12-21",
} as const;

export type LegalSlug =
  | "imprint"
  | "terms"
  | "privacy"
  | "cookies"
  | "subprocessors";

export const LEGAL_SLUGS: LegalSlug[] = [
  "imprint",
  "terms",
  "privacy",
  "cookies",
  "subprocessors",
];

export interface LegalSection {
  heading: string;
  paragraphs?: string[];
  items?: string[];
}

export interface LegalDocument {
  title: string;
  sections: LegalSection[];
}

export type LegalContent = Record<LegalSlug, LegalDocument>;

export function interpolateLegal(text: string): string {
  return text
    .replaceAll("{operator}", LEGAL_INFO.operator)
    .replaceAll("{responsible}", LEGAL_INFO.responsible)
    .replaceAll("{email}", LEGAL_INFO.contactEmail)
    .replaceAll("{repo}", LEGAL_INFO.repositoryUrl)
    .replaceAll("{license}", LEGAL_INFO.license)
    .replaceAll("{updated}", LEGAL_INFO.updated);
}

export function isLegalSlug(value: string): value is LegalSlug {
  return (LEGAL_SLUGS as string[]).includes(value);
}
