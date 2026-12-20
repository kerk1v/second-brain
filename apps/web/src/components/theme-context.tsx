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

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function ThemeSelect({ className = "" }: { className?: string }) {
  const { t } = useI18n();
  const { theme, pending, error, setTheme } = useTheme();
  const [message, setMessage] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  async function handleChange(next: string) {
    setMessage(null);
    setFailed(false);
    const ok = await setTheme(next as ThemeId);
    if (ok) setMessage(t("theme.saved"));
    else setFailed(true);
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
      {failed && error ? (
        <span role="alert" className="max-w-48 text-xs text-destructive">
          {error}
        </span>
      ) : null}
    </span>
  );
}
