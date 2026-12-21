"use client";

import Link from "next/link";
import { Layers } from "lucide-react";
import { QuickCapture } from "@/components/quick-capture";
import {
  BrandMark,
  DevBanner,
  FocusModeButton,
  LanguageToggle,
  NotificationsLink,
  OfflineBadges,
  SearchLink,
  SignOutButton,
  useShellNav,
  type ShellFrameProps,
} from "@/components/shell/shell-common";
import { ThemeSelect, useTheme } from "@/components/theme-context";
import { WorkspaceSwitcher } from "@/components/workspace-switcher";
import { useI18n } from "@/lib/i18n";

export function TriageDeskShell({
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
    <div data-theme={theme} className="flex min-h-screen flex-col bg-background text-foreground">
      <DevBanner devMode={devMode} />
      <header className="border-b border-border bg-card px-4 py-3 sm:px-6">
        <div className="flex flex-wrap items-center gap-3">
          <Link href={`/app/${workspace.id}`} className="flex items-center gap-2">
            <BrandMark />
            <span className="flex flex-col leading-tight">
              <span className="text-sm font-semibold">{t("common.appName")}</span>
              <span className="text-[11px] text-muted-foreground">
                {workspace.name}
                {userName ? ` · ${userName}` : ""}
              </span>
            </span>
          </Link>
          <WorkspaceSwitcher workspaces={workspaces} current={workspace} />
          <nav aria-label={t("nav.primary")} className="hidden lg:block">
            <ul className="flex items-center gap-1 text-sm text-muted-foreground">
              {nav.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={item.active ? "page" : undefined}
                      className={
                        item.active
                          ? "inline-flex items-center gap-1.5 rounded-lg bg-accent px-2.5 py-1.5 font-medium text-primary"
                          : "inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 hover:bg-muted hover:text-foreground"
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
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <OfflineBadges workspaceId={workspace.id} userId={userId} />
            <SearchLink workspaceId={workspace.id} className="hidden xl:inline-flex" />
            <QuickCapture workspaceId={workspace.id} userId={userId} />
            <ThemeSelect />
            <FocusModeButton focusMode={focusMode} onToggleFocus={onToggleFocus} />
            <LanguageToggle />
            <NotificationsLink workspaceId={workspace.id} />
            <SignOutButton iconOnly />
          </div>
        </div>
        <nav aria-label={t("nav.primary")} className="mt-2 lg:hidden">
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
      </header>

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-5 px-4 py-6 sm:px-6">
        {children}
      </main>

      <footer className="border-t border-border px-4 py-3 text-xs text-muted-foreground sm:px-6">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5">
            <Layers aria-hidden="true" className="h-3.5 w-3.5" />
            {t("shell.triageFooter")}
          </span>
          <span className="truncate">{userEmail}</span>
        </div>
      </footer>
    </div>
  );
}
