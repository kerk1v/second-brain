"use client";

import Link from "next/link";
import { Command } from "lucide-react";
import { QuickCapture } from "@/components/quick-capture";
import {
  BrandMark,
  DevBanner,
  FocusModeButton,
  LanguageToggle,
  NotificationsLink,
  OfflineBadges,
  SignOutButton,
  useShellNav,
  type ShellFrameProps,
} from "@/components/shell/shell-common";
import { ThemeSelect, useTheme } from "@/components/theme-context";
import { WorkspaceSwitcher } from "@/components/workspace-switcher";
import { useI18n } from "@/lib/i18n";

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded-md border border-input bg-background px-1.5 py-0.5 font-mono text-[10px] font-medium text-muted-foreground">
      {children}
    </kbd>
  );
}

export function CommandDeckShell({
  workspace,
  workspaces,
  userId,
  userEmail,
  userName,
  devMode,
  focusMode,
  onToggleFocus,
  isOperator = false,
  children,
}: ShellFrameProps) {
  const { t } = useI18n();
  const { theme } = useTheme();
  const nav = useShellNav(workspace, isOperator);

  return (
    <div data-theme={theme} className="flex min-h-screen bg-background text-foreground">
      <aside
        aria-label={t("nav.primary")}
        className="sticky top-0 hidden h-screen w-16 shrink-0 flex-col items-center gap-2 border-r border-border bg-card py-4 sm:flex"
      >
        <Link
          href={`/app/${workspace.id}`}
          aria-label={t("common.appName")}
          className="mb-2"
        >
          <BrandMark className="bg-foreground text-background" />
        </Link>
        <nav aria-label={t("nav.primary")}>
          <ul className="flex flex-col items-center gap-1.5">
            {nav.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    title={t(item.key)}
                    aria-label={t(item.key)}
                    aria-current={item.active ? "page" : undefined}
                    className={
                      item.active
                        ? "flex h-10 w-10 items-center justify-center rounded-xl bg-accent text-primary"
                        : "flex h-10 w-10 items-center justify-center rounded-xl text-muted-foreground hover:bg-muted hover:text-foreground"
                    }
                  >
                    <Icon aria-hidden="true" className="h-[18px] w-[18px]" />
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <DevBanner devMode={devMode} />
        <header className="flex flex-wrap items-center gap-3 border-b border-border bg-card px-4 py-3 sm:px-5">
          <Link
            href={`/app/${workspace.id}/search`}
            className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-sm text-muted-foreground hover:bg-muted"
          >
            <Command aria-hidden="true" className="h-4 w-4 text-primary" />
            <span className="truncate">{t("shell.commandSearch")}</span>
            <span className="ml-auto hidden items-center gap-1 sm:flex">
              <Kbd>/</Kbd>
            </span>
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <WorkspaceSwitcher workspaces={workspaces} current={workspace} />
            <OfflineBadges workspaceId={workspace.id} userId={userId} />
            <QuickCapture workspaceId={workspace.id} userId={userId} />
            <ThemeSelect />
            <FocusModeButton focusMode={focusMode} onToggleFocus={onToggleFocus} />
            <LanguageToggle />
            <NotificationsLink workspaceId={workspace.id} />
            <SignOutButton iconOnly />
          </div>
        </header>

        <nav aria-label={t("nav.primary")} className="border-b border-border bg-card px-3 py-2 sm:hidden">
          <ul className="flex items-center gap-1 overflow-x-auto">
            {nav.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={item.active ? "page" : undefined}
                    className={
                      item.active
                        ? "flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-accent px-2.5 py-1.5 text-sm font-medium text-primary"
                        : "flex items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-sm text-muted-foreground"
                    }
                  >
                    <Icon aria-hidden="true" className="h-4 w-4" />
                    {t(item.key)}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-5">
          {children}
        </main>

        <footer className="flex flex-wrap items-center gap-3 border-t border-border bg-card px-4 py-2 text-xs text-muted-foreground">
          <OfflineBadges workspaceId={workspace.id} userId={userId} />
          <span className="inline-flex items-center gap-1.5">
            <Kbd>/</Kbd>
            {t("nav.search")}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Kbd>F</Kbd>
            {t("editor.focusMode")}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Kbd>G</Kbd>
            {t("nav.graph")}
          </span>
          <span className="ml-auto truncate">
            {workspace.name} · {userName || userEmail}
          </span>
        </footer>
      </div>
    </div>
  );
}
