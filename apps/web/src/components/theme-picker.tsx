"use client";

import { useState } from "react";
import { Check } from "lucide-react";
import { VariantPreview } from "@/components/mockups/variant-preview";
import { useTheme } from "@/components/theme-context";
import { useI18n } from "@/lib/i18n";
import { DEFAULT_THEME, THEMES, type ThemeId } from "@/lib/themes";

export function ThemePicker() {
  const { t } = useI18n();
  const { theme, pending, error, setTheme } = useTheme();
  const [message, setMessage] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  async function choose(next: ThemeId) {
    setMessage(null);
    setFailed(false);
    const ok = await setTheme(next);
    if (ok) setMessage(t("theme.saved"));
    else setFailed(true);
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">{t("settings.appearanceSubtitle")}</p>
      <div className="grid gap-4 md:grid-cols-2">
        {THEMES.map((item) => {
          const name = t(item.nameKey);
          const selected = theme === item.id;
          return (
            <button
              key={item.id}
              type="button"
              aria-pressed={selected}
              aria-label={t("theme.use", { name })}
              disabled={pending}
              onClick={() => void choose(item.id)}
              className={`flex flex-col gap-2 rounded-xl border p-4 text-left transition-colors ${
                selected
                  ? "border-primary bg-accent/60 ring-1 ring-primary"
                  : "border-border bg-card hover:bg-muted"
              }`}
            >
              <span className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold">{name}</span>
                {item.id === DEFAULT_THEME ? (
                  <span className="rounded-full border border-border bg-background px-2 py-0.5 text-[11px] text-muted-foreground">
                    {t("theme.default")}
                  </span>
                ) : null}
                {selected ? (
                  <span className="ml-auto inline-flex items-center gap-1 text-xs font-medium text-primary">
                    <Check aria-hidden="true" className="h-3.5 w-3.5" />
                    {t("theme.current")}
                  </span>
                ) : null}
              </span>
              <span className="text-xs text-muted-foreground">{t(item.taglineKey)}</span>
              <VariantPreview id={item.id} />
              <span className="text-xs leading-relaxed text-muted-foreground">
                {t(item.descriptionKey)}
              </span>
            </button>
          );
        })}
      </div>
      <p role="status" aria-live="polite" className="min-h-5 text-sm text-muted-foreground">
        {pending ? t("theme.saving") : (message ?? "")}
      </p>
      {failed && error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}
