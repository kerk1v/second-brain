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
import { ApiError, apiFetch } from "@/lib/api-client";
import { workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import { THEMES } from "@/lib/themes";
import type { ThemeId } from "@/lib/themes";
import type { Preferences } from "@/lib/types";

interface ThemeContextValue {
  theme: ThemeId;
  pending: boolean;
  error: string | null;
  setTheme: (theme: ThemeId) => Promise<boolean>;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: "quiet-rail",
  pending: false,
  error: null,
  setTheme: async () => false,
});

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}

interface ThemeProviderProps {
  initialTheme: ThemeId;
  workspaceId: string;
  children: ReactNode;
}

export function ThemeProvider({
  initialTheme,
  workspaceId,
  children,
}: ThemeProviderProps) {
  const { t } = useI18n();
  const [theme, setThemeState] = useState<ThemeId>(initialTheme);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dismissError = useCallback(() => setError(null), []);

  useEffect(() => {
    // Sync when the server sends a new theme for this workspace.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setThemeState(initialTheme);
  }, [initialTheme, workspaceId]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const setTheme = useCallback(
    async (next: ThemeId): Promise<boolean> => {
      if (next === theme) return true;
      if (pending) return false;
      const previous = theme;
      setThemeState(next);
      setPending(true);
      setError(null);
      try {
        await apiFetch<Preferences>(`${workspaceEndpoint(workspaceId)}/preferences`, {
          method: "PUT",
          body: JSON.stringify({ theme: next }),
        });
        return true;
      } catch (err) {
        setThemeState(previous);
        setError(err instanceof ApiError ? err.problem.detail : t("theme.saveFailed"));
        return false;
      } finally {
        setPending(false);
      }
    },
    [pending, t, theme, workspaceId],
  );

  const value = useMemo<ThemeContextValue>(
    () => ({ theme, pending, error, setTheme }),
    [error, pending, setTheme, theme],
  );

  return (
    <ThemeContext.Provider value={value}>
      {children}
      {error ? (
        <div
          role="alert"
          className="fixed bottom-4 left-1/2 z-50 flex -translate-x-1/2 items-center gap-3 rounded-md border border-destructive/40 bg-card px-4 py-2 text-sm text-destructive shadow-lg"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={dismissError}
            aria-label={t("theme.dismiss")}
            className="rounded px-1 text-base leading-none hover:bg-muted"
          >
            ×
          </button>
        </div>
      ) : null}
    </ThemeContext.Provider>
  );
}

export function ThemeSelect({ className = "" }: { className?: string }) {
  const { t } = useI18n();
  const { theme, pending, setTheme } = useTheme();
  const [message, setMessage] = useState<string | null>(null);

  async function handleChange(next: string) {
    setMessage(null);
    const ok = await setTheme(next as ThemeId);
    if (ok) setMessage(t("theme.saved"));
  }

  return (
    <span className={`inline-flex flex-col gap-1 ${className}`}>
      <label className="inline-flex items-center gap-2 text-xs text-muted-foreground">
        <span className="sr-only sm:not-sr-only">{t("theme.label")}</span>
        <select
          aria-label={t("theme.label")}
          value={theme}
          disabled={pending}
          onChange={(event) => void handleChange(event.target.value)}
          className="h-8 rounded-md border border-border bg-card px-2 text-xs text-foreground"
        >
          {THEMES.map((item) => (
            <option key={item.id} value={item.id}>
              {t(item.nameKey)}
            </option>
          ))}
        </select>
      </label>
      <span role="status" aria-live="polite" className="sr-only">
        {pending ? t("theme.saving") : (message ?? "")}
      </span>
    </span>
  );
}
