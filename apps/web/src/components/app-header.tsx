"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Bell, Focus, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { WorkspaceSwitcher } from "@/components/workspace-switcher";
import { QuickCapture } from "@/components/quick-capture";
import { useI18n } from "@/lib/i18n";
import { readQueue, subscribeQueue } from "@/lib/offline-queue";
import type { Workspace } from "@/lib/types";

interface AppHeaderProps {
  workspace: Workspace;
  workspaces: Workspace[];
  userId: string;
  userEmail: string;
  devMode: boolean;
  focusMode: boolean;
  onToggleFocus: () => void;
}

export function AppHeader({
  workspace,
  workspaces,
  userId,
  userEmail,
  devMode,
  focusMode,
  onToggleFocus,
}: AppHeaderProps) {
  const router = useRouter();
  const { t, locale, setLocale } = useI18n();
  const [online, setOnline] = useState(true);
  const [queued, setQueued] = useState(0);

  useEffect(() => {
    const refresh = () => {
      setOnline(typeof navigator === "undefined" ? true : navigator.onLine !== false);
      setQueued(
        readQueue().filter(
          (item) => item.workspaceId === workspace.id && item.userId === userId,
        ).length,
      );
    };
    refresh();
    window.addEventListener("online", refresh);
    window.addEventListener("offline", refresh);
    const unsubscribe = subscribeQueue(refresh);
    return () => {
      window.removeEventListener("online", refresh);
      window.removeEventListener("offline", refresh);
      unsubscribe();
    };
  }, [workspace.id, userId]);

  async function signOut() {
    await fetch("/api/auth/sign-out", { method: "POST" });
    router.replace("/sign-in");
    router.refresh();
  }

  const navItems = [
    { href: `/app/${workspace.id}`, key: "nav.now" as const },
    { href: `/app/${workspace.id}/inbox`, key: "nav.inbox" as const },
    { href: `/app/${workspace.id}/notes`, key: "nav.notes" as const },
    { href: `/app/${workspace.id}/search`, key: "nav.search" as const },
    { href: `/app/${workspace.id}/graph`, key: "nav.graph" as const },
    { href: `/app/${workspace.id}/trash`, key: "nav.trash" as const },
    { href: `/app/${workspace.id}/settings`, key: "nav.settings" as const },
  ];

  return (
    <header className="border-b border-border bg-card">
      {devMode && !focusMode ? (
        <p className="bg-muted px-4 py-1 text-center text-xs text-muted-foreground">
          {t("auth.testBanner")}
        </p>
      ) : null}
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3">
        <Link href={`/app/${workspace.id}`} className="text-sm font-semibold">
          {t("common.appName")}
        </Link>
        {!focusMode ? (
          <>
            <WorkspaceSwitcher workspaces={workspaces} current={workspace} />
            <nav aria-label={t("nav.primary")} className="flex flex-wrap items-center gap-1">
              {navItems.map((item) => (
                item.key === "nav.trash" && workspace.role === "viewer" ? null : (
                <Link
                  key={item.href}
                  href={item.href}
                  className="rounded-md px-2 py-1 text-sm text-muted-foreground hover:bg-muted hover:text-foreground"
                >
                  {t(item.key)}
                </Link>
                )
              ))}
            </nav>
          </>
        ) : null}
        <div className="ml-auto flex items-center gap-2">
          {!online ? (
            <span role="status" className="rounded-md bg-muted px-2 py-1 text-xs">
              {t("offline.label")}
            </span>
          ) : null}
          {queued > 0 ? (
            <span role="status" className="rounded-md bg-muted px-2 py-1 text-xs">
              {t("offline.queued", { count: queued })}
            </span>
          ) : null}
          {!focusMode ? (
            <>
              <QuickCapture workspaceId={workspace.id} userId={userId} />
              <Link
                href={`/app/${workspace.id}/settings#notifications`}
                aria-label={t("settings.notifications")}
                className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border hover:bg-muted"
              >
                <Bell aria-hidden="true" className="h-4 w-4" />
              </Link>
            </>
          ) : null}
          <Button
            variant="ghost"
            size="sm"
            onClick={onToggleFocus}
            aria-label={focusMode ? t("editor.exitFocus") : t("editor.focusMode")}
          >
            <Focus aria-hidden="true" className="h-4 w-4" />
          </Button>
          <div className="flex items-center gap-1" role="group" aria-label={t("settings.language")}>
            {(["en", "es"] as const).map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => setLocale(code)}
                aria-pressed={locale === code}
                className={`rounded px-2 py-1 text-xs ${
                  locale === code
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:bg-muted"
                }`}
              >
                {code.toUpperCase()}
              </button>
            ))}
          </div>
          {!focusMode ? (
            <span className="hidden text-xs text-muted-foreground lg:inline">
              {userEmail}
            </span>
          ) : null}
          <Button variant="ghost" size="sm" onClick={signOut}>
            <LogOut aria-hidden="true" className="h-4 w-4" />
            <span className="sr-only sm:not-sr-only">{t("common.signOut")}</span>
          </Button>
        </div>
      </div>
    </header>
  );
}
