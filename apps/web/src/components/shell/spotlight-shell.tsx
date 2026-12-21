"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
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
import { QuickCapture } from "@/components/quick-capture";
import { useI18n } from "@/lib/i18n";

export function SpotlightShell({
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
  const router = useRouter();

  return (
    <div data-theme={theme} className="flex min-h-screen flex-col bg-background text-foreground">
      <DevBanner devMode={devMode} />
      <header className="flex flex-wrap items-center gap-3 px-5 py-4 sm:px-8">
        <Link href={`/app/${workspace.id}`} className="flex items-center gap-2">
          <BrandMark className="rounded-2xl bg-foreground text-background" />
          <span className="text-sm font-semibold tracking-tight">{t("common.appName")}</span>
        </Link>
        <WorkspaceSwitcher workspaces={workspaces} current={workspace} />
        <div className="mx-auto hidden w-full max-w-md lg:flex">
          <SearchLink workspaceId={workspace.id} className="w-full rounded-full shadow-sm" />
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2 sm:ml-0">
          <OfflineBadges workspaceId={workspace.id} userId={userId} />
          <QuickCapture workspaceId={workspace.id} userId={userId} />
          <ThemeSelect />
          <FocusModeButton focusMode={focusMode} onToggleFocus={onToggleFocus} />
          <LanguageToggle />
          <NotificationsLink workspaceId={workspace.id} />
          <SignOutButton iconOnly />
        </div>
      </header>

      <main className="mx-auto w-full max-w-3xl flex-1 px-5 pb-10 pt-2 sm:px-8">
        {children}
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-8">
          <nav aria-label={t("nav.primary")}>
            <ul className="flex flex-wrap items-center gap-1 text-sm text-muted-foreground">
              {nav.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={item.active ? "page" : undefined}
                      className={
                        item.active
                          ? "inline-flex items-center gap-1.5 rounded-full bg-accent px-3 py-1.5 font-medium text-primary"
                          : "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 hover:bg-muted hover:text-foreground"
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
          <div className="flex items-center gap-3 text-xs text-muted-foreground">
            <button
              type="button"
              onClick={() => router.push(`/app/${workspace.id}/settings`)}
              className="inline-flex items-center gap-1.5 hover:text-foreground"
            >
              {workspace.name}
            </button>
            <span className="hidden sm:inline">{userEmail}</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
