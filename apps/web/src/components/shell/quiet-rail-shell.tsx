"use client";

import Link from "next/link";
import { Focus } from "lucide-react";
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

export function QuietRailShell({
  workspace,
  workspaces,
  userId,
  userEmail,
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
    <div data-theme={theme} className="min-h-screen bg-background text-foreground">
      <DevBanner devMode={devMode} />
      <div className="flex">
        <aside
          aria-label={t("nav.sidebar")}
          className="hidden lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-60 lg:shrink-0 lg:flex-col lg:gap-4 lg:overflow-y-auto lg:border-r lg:border-border lg:bg-card lg:px-4 lg:py-5"
        >
          <Link href={`/app/${workspace.id}`} className="flex items-center gap-2 px-1">
            <BrandMark />
            <span className="text-sm font-semibold tracking-tight">
              {t("common.appName")}
            </span>
          </Link>

          <div className="rounded-xl border border-border bg-background px-2 py-1.5">
            <WorkspaceSwitcher workspaces={workspaces} current={workspace} />
          </div>

          <nav aria-label={t("nav.primary")}>
            <ul className="flex flex-col gap-1">
              {nav.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={item.active ? "page" : undefined}
                      className={
                        item.active
                          ? "flex items-center gap-2.5 rounded-xl bg-accent px-3 py-2 text-sm font-semibold text-primary"
                          : "flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-muted-foreground hover:bg-muted hover:text-foreground"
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

          <div className="mt-auto flex flex-col gap-3">
            <ThemeSelect />
            <button
              type="button"
              onClick={onToggleFocus}
              aria-label={t("editor.focusMode")}
              className="flex items-center justify-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-sm font-medium text-foreground hover:bg-muted"
            >
              <Focus aria-hidden="true" className="h-4 w-4" />
              {t("editor.focusMode")}
              <kbd className="ml-auto rounded border border-input bg-muted px-1.5 text-[10px] text-muted-foreground">
                F
              </kbd>
            </button>
            <div className="flex items-center justify-between gap-2">
              <LanguageToggle />
              <SignOutButton iconOnly />
            </div>
            <p className="truncate px-1 text-xs text-muted-foreground">{userEmail}</p>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex flex-col gap-2 border-b border-border bg-card px-4 py-3 lg:hidden">
            <div className="flex flex-wrap items-center gap-2">
              <Link href={`/app/${workspace.id}`} className="flex items-center gap-2">
                <BrandMark />
                <span className="text-sm font-semibold">{t("common.appName")}</span>
              </Link>
              <WorkspaceSwitcher workspaces={workspaces} current={workspace} />
              <span className="ml-auto flex items-center gap-2">
                <OfflineBadges workspaceId={workspace.id} userId={userId} />
                <QuickCapture workspaceId={workspace.id} userId={userId} />
                <FocusModeButton focusMode={focusMode} onToggleFocus={onToggleFocus} />
              </span>
            </div>
            <nav aria-label={t("nav.primary")} className="overflow-x-auto">
              <ul className="flex items-center gap-1">
                {nav.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.href}>
                      <Link
                        href={item.href}
                        aria-current={item.active ? "page" : undefined}
                        className={
                          item.active
                            ? "flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-accent px-2.5 py-1.5 text-sm font-semibold text-primary"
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
            <div className="flex flex-wrap items-center gap-2">
              <ThemeSelect />
              <LanguageToggle />
              <SignOutButton iconOnly />
            </div>
          </header>

          <header className="hidden items-center gap-3 border-b border-border bg-card px-5 py-3 sm:px-7 lg:flex">
            <p className="min-w-0 truncate text-sm font-medium">{workspace.name}</p>
            <div className="ml-auto flex items-center gap-2">
              <OfflineBadges workspaceId={workspace.id} userId={userId} />
              <QuickCapture workspaceId={workspace.id} userId={userId} />
              <NotificationsLink workspaceId={workspace.id} />
            </div>
          </header>

          <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
