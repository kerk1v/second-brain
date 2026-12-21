"use client";

import { useI18n } from "@/lib/i18n";
import { LOCALE_IDS, LOCALE_NAMES, type Locale } from "@/lib/locales";

export function LanguageSelect({
  className = "",
  ariaLabel,
}: {
  className?: string;
  ariaLabel?: string;
}) {
  const { t, locale, setLocale } = useI18n();
  return (
    <select
      aria-label={ariaLabel ?? t("settings.language")}
      value={locale}
      onChange={(event) => setLocale(event.target.value as Locale)}
      className={`h-8 rounded-md border border-border bg-card px-2 text-xs text-foreground ${className}`}
    >
      {LOCALE_IDS.map((code) => (
        <option key={code} value={code}>
          {LOCALE_NAMES[code]}
        </option>
      ))}
    </select>
  );
}
