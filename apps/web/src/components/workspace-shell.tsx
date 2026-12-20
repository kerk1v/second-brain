"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { AppHeader } from "@/components/app-header";
import { ThemeProvider } from "@/components/theme-context";
import { DEFAULT_THEME, type ThemeId } from "@/lib/themes";
import type { MeResponse, Workspace } from "@/lib/types";

const FocusModeContext = createContext(false);

export function useFocusMode(): boolean {
  return useContext(FocusModeContext);
}

interface WorkspaceShellProps {
  me: MeResponse;
  workspace: Workspace;
  devMode: boolean;
  initialTheme?: ThemeId;
  children: ReactNode;
}

export function WorkspaceShell({
  me,
  workspace,
  devMode,
  initialTheme = DEFAULT_THEME,
  children,
}: WorkspaceShellProps) {
  const [focusMode, setFocusMode] = useState(false);

  useEffect(() => {
    if (window.localStorage.getItem("sb_focus_mode") === "1") {
      // One-time sync from localStorage (external store).
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setFocusMode(true);
    }
  }, []);

  function toggleFocus() {
    setFocusMode((current) => {
      const next = !current;
      window.localStorage.setItem("sb_focus_mode", next ? "1" : "0");
      return next;
    });
  }

  return (
    <ThemeProvider initialTheme={initialTheme} workspaceId={workspace.id}>
    <div className={focusMode ? "min-h-screen bg-background" : "min-h-screen"}>
      <AppHeader
        workspace={workspace}
        workspaces={me.workspaces}
        userId={me.user.id}
        userEmail={me.user.email}
        devMode={devMode}
        focusMode={focusMode}
        onToggleFocus={toggleFocus}
      />
      <FocusModeContext.Provider value={focusMode}>
        <main
          className={
            focusMode
              ? "mx-auto max-w-3xl px-4 py-6"
              : "mx-auto max-w-6xl px-4 py-6"
          }
        >
          {children}
        </main>
      </FocusModeContext.Provider>
    </div>
    </ThemeProvider>
  );
}
