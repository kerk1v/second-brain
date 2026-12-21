"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { en, type MessageKey } from "@/lib/messages/en";
import { es } from "@/lib/messages/es";
import { de } from "@/lib/messages/de";
import { fr } from "@/lib/messages/fr";
import { it } from "@/lib/messages/it";
import { pt } from "@/lib/messages/pt";
import { nl } from "@/lib/messages/nl";
import { uk } from "@/lib/messages/uk";
import { pl } from "@/lib/messages/pl";
import { ru } from "@/lib/messages/ru";
import { isLocale, LOCALE_IDS, type Locale } from "@/lib/locales";

export type { Locale } from "@/lib/locales";
export { LOCALE_IDS };
export const LOCALES: Locale[] = [...LOCALE_IDS];
const catalogs: Record<Locale, Record<string, string>> = {
  en,
  es,
  de,
  fr,
  it,
  pt,
  nl,
  uk,
  pl,
  ru,
};
const STORAGE_KEY = "sb_locale";

export function translate(
  locale: Locale,
  key: MessageKey,
  vars?: Record<string, string | number>,
): string {
  let text = catalogs[locale]?.[key] ?? en[key] ?? key;
  if (vars) {
    for (const [name, value] of Object.entries(vars)) {
      text = text.replaceAll(`{${name}}`, String(value));
    }
  }
  return text;
}

interface I18nContextValue {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue>({
  locale: "en",
  setLocale: () => {},
  t: (key, vars) => translate("en", key, vars),
});

export function I18nProvider({
  children,
  initialLocale,
}: {
  children: ReactNode;
  initialLocale?: Locale;
}) {
  const [locale, setLocaleState] = useState<Locale>(() => {
    if (initialLocale) return initialLocale;
    if (typeof window !== "undefined") {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      if (isLocale(stored)) return stored;
    }
    return "en";
  });

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = locale;
    }
  }, [locale]);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(STORAGE_KEY, next);
    }
    if (typeof document !== "undefined") {
      document.documentElement.lang = next;
    }
  }, []);

  const value = useMemo<I18nContextValue>(
    () => ({
      locale,
      setLocale,
      t: (key, vars) => translate(locale, key, vars),
    }),
    [locale, setLocale],
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  return useContext(I18nContext);
}
