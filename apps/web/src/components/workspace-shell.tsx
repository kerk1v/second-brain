"use client";

import { useEffect, useState, type ReactNode } from "react";
import { AppHeader } from "@/components/app-header";
import type { MeResponse, Workspace } from "@/lib/types";

interface WorkspaceShellProps {
  me: MeResponse;
  workspace: Workspace;
  devMode: boolean;
  children: ReactNode;
}

export function WorkspaceShell({
  me,
  workspace,
  devMode,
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
      <main className={focusMode ? "mx-auto max-w-3xl px-4 py-6" : "mx-auto max-w-6xl px-4 py-6"}>
        {children}
      </main>
    </div>
  );
}
