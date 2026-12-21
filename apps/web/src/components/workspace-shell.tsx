"use client";

import { useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { CommandDeckShell } from "@/components/shell/command-deck-shell";
import { QuietRailShell } from "@/components/shell/quiet-rail-shell";
import { SpotlightShell } from "@/components/shell/spotlight-shell";
import { TriageDeskShell } from "@/components/shell/triage-desk-shell";
import {
  DevBanner,
  FocusModeButton,
  type ShellFrameProps,
} from "@/components/shell/shell-common";
import { ThemeProvider, useTheme } from "@/components/theme-context";
import { DEFAULT_THEME, type ThemeId } from "@/lib/themes";
import type { MeResponse, Workspace } from "@/lib/types";

const FocusModeContext = createContext(false);
const FocusToggleContext = createContext<() => void>(() => {});

export function useFocusMode(): boolean {
  return useContext(FocusModeContext);
}

export function useFocusToggle(): () => void {
  return useContext(FocusToggleContext);
}

interface WorkspaceShellProps {
  me: MeResponse;
  workspace: Workspace;
  devMode: boolean;
  initialTheme?: ThemeId;
  children: ReactNode;
}

function FocusFrame({
  devMode,
  focusMode,
  onToggleFocus,
  children,
}: ShellFrameProps) {
  const { theme } = useTheme();
  return (
    <div data-theme={theme} className="min-h-screen bg-background text-foreground">
      <DevBanner devMode={devMode} />
      <div className="mx-auto flex max-w-3xl justify-end px-4 pt-4">
        <FocusModeButton focusMode={focusMode} onToggleFocus={onToggleFocus} />
      </div>
      <main className="mx-auto max-w-3xl px-4 py-6">{children}</main>
    </div>
  );
}

function ThemeFrame(props: ShellFrameProps) {
  const { theme } = useTheme();
  if (props.focusMode) return <FocusFrame {...props} />;
  switch (theme) {
    case "spotlight":
      return <SpotlightShell {...props} />;
    case "command-deck":
      return <CommandDeckShell {...props} />;
    case "triage-desk":
      return <TriageDeskShell {...props} />;
    case "quiet-rail":
    default:
      return <QuietRailShell {...props} />;
  }
}

export function WorkspaceShell({
  me,
  workspace,
  devMode,
  initialTheme = DEFAULT_THEME,
  children,
}: WorkspaceShellProps) {
  const router = useRouter();
  const [focusMode, setFocusMode] = useState(false);

  useEffect(() => {
    if (window.localStorage.getItem("sb_focus_mode") === "1") {
      // One-time sync from localStorage (external store).
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setFocusMode(true);
    }
  }, []);

  const toggleFocus = useCallback(() => {
    setFocusMode((current) => {
      const next = !current;
      window.localStorage.setItem("sb_focus_mode", next ? "1" : "0");
      return next;
    });
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }
      const target = event.target;
      if (
        target instanceof HTMLElement &&
        (target.isContentEditable ||
          ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) ||
          target.getAttribute("role") === "textbox")
      ) {
        return;
      }
      const key = event.key.toLowerCase();
      if (key === "f") {
        event.preventDefault();
        toggleFocus();
      } else if (key === "g") {
        router.push(`/app/${workspace.id}/graph`);
      } else if (key === "/") {
        event.preventDefault();
        router.push(`/app/${workspace.id}/search`);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router, toggleFocus, workspace.id]);

  const userName = me.user.display_name || me.user.email.split("@")[0];

  return (
    <ThemeProvider initialTheme={initialTheme} workspaceId={workspace.id}>
      <FocusModeContext.Provider value={focusMode}>
        <FocusToggleContext.Provider value={toggleFocus}>
          <ThemeFrame
            workspace={workspace}
            workspaces={me.workspaces}
            userId={me.user.id}
            userEmail={me.user.email}
            userName={userName}
            devMode={devMode}
            focusMode={focusMode}
            onToggleFocus={toggleFocus}
            isOperator={Boolean(me.user.is_operator)}
          >
            {children}
          </ThemeFrame>
        </FocusToggleContext.Provider>
      </FocusModeContext.Provider>
    </ThemeProvider>
  );
}
