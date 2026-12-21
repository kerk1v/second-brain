"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  Bell,
  Focus,
  FileText,
  Home,
  Inbox,
  LogOut,
  Network,
  Search,
  Settings,
  Shield,
  Sparkles,
  Trash2,
  type LucideIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { MessageKey } from "@/lib/messages/en";
import { useI18n } from "@/lib/i18n";
import { readQueue, subscribeQueue } from "@/lib/offline-queue";
import type { Workspace } from "@/lib/types";

export interface ShellFrameProps {
  workspace: Workspace;
  workspaces: Workspace[];
  userId: string;
  userEmail: string;
  userName: string;
  devMode: boolean;
  focusMode: boolean;
  onToggleFocus: () => void;
  isOperator?: boolean;
  children: ReactNode;
}

export interface ShellNavItem {
  href: string;
  key: MessageKey;
  icon: LucideIcon;
  active: boolean;
}

export function buildNavItems(
  workspace: Workspace,
  isOperator = false,
): Array<Omit<ShellNavItem, "active">> {
  const items: Array<Omit<ShellNavItem, "active">> = [
    { href: `/app/${workspace.id}`, key: "nav.now", icon: Home },
    { href: `/app/${workspace.id}/inbox`, key: "nav.inbox", icon: Inbox },
    { href: `/app/${workspace.id}/notes`, key: "nav.notes", icon: FileText },
    { href: `/app/${workspace.id}/assistant`, key: "nav.assistant", icon: Sparkles },
    { href: `/app/${workspace.id}/search`, key: "nav.search", icon: Search },
    { href: `/app/${workspace.id}/graph`, key: "nav.graph", icon: Network },
    { href: `/app/${workspace.id}/trash`, key: "nav.trash", icon: Trash2 },
    { href: `/app/${workspace.id}/settings`, key: "nav.settings", icon: Settings },
  ];
  if (isOperator) {
    items.push({ href: "/admin", key: "nav.admin", icon: Shield });
  }
  return items.filter(
    (item) =>
      !(
        (item.key === "nav.trash" || item.key === "nav.assistant") &&
        workspace.role === "viewer"
      ),
  );
}

export function useShellNav(workspace: Workspace, isOperator = false): ShellNavItem[] {
  const pathname = usePathname() ?? "";
  return useMemo(() => {
    return buildNavItems(workspace, isOperator).map((item) => {
      const root = `/app/${workspace.id}`;
      const active =
        item.href === root
          ? pathname === root
          : pathname === item.href || pathname.startsWith(`${item.href}/`);
      return { ...item, active };
    });
  }, [isOperator, pathname, workspace]);
}

export function useShellStatus(workspaceId: string, userId: string) {
  const [online, setOnline] = useState(true);
  const [queued, setQueued] = useState(0);

  useEffect(() => {
    const refresh = () => {
      setOnline(typeof navigator === "undefined" ? true : navigator.onLine !== false);
      setQueued(
        readQueue().filter(
          (item) => item.workspaceId === workspaceId && item.userId === userId,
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
  }, [workspaceId, userId]);

  return { online, queued };
}

export function DevBanner({ devMode }: { devMode: boolean }) {
  const { t } = useI18n();
  if (!devMode) return null;
  return (
    <p className="bg-muted px-4 py-1 text-center text-xs text-muted-foreground">
      {t("auth.testBanner")}
    </p>
  );
}

export function BrandMark({ className = "" }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={`flex h-8 w-8 items-center justify-center rounded-xl bg-primary text-sm font-bold text-primary-foreground ${className}`}
    >
      S
    </span>
  );
}

export function OfflineBadges({
  workspaceId,
  userId,
}: {
  workspaceId: string;
  userId: string;
}) {
  const { t } = useI18n();
  const { online, queued } = useShellStatus(workspaceId, userId);
  if (online && queued === 0) return null;
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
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
    </span>
  );
}

export function LanguageToggle() {
  const { t, locale, setLocale } = useI18n();
  return (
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
  );
}

export function SignOutButton({ iconOnly = false }: { iconOnly?: boolean }) {
  const router = useRouter();
  const { t } = useI18n();

  async function signOut() {
    await fetch("/api/auth/sign-out", { method: "POST" });
    router.replace("/sign-in");
    router.refresh();
  }

  return (
    <Button
      variant="ghost"
      size="sm"
      onClick={() => void signOut()}
      aria-label={t("common.signOut")}
    >
      <LogOut aria-hidden="true" className="h-4 w-4" />
      {iconOnly ? null : (
        <span className="sr-only sm:not-sr-only">{t("common.signOut")}</span>
      )}
    </Button>
  );
}

export function FocusModeButton({
  focusMode,
  onToggleFocus,
}: {
  focusMode: boolean;
  onToggleFocus: () => void;
}) {
  const { t } = useI18n();
  return (
    <Button
      variant="outline"
      size="sm"
      onClick={onToggleFocus}
      aria-label={focusMode ? t("editor.exitFocus") : t("editor.focusMode")}
    >
      <Focus aria-hidden="true" className="h-4 w-4" />
      <span className="hidden sm:inline">
        {focusMode ? t("editor.exitFocus") : t("editor.focusMode")}
      </span>
    </Button>
  );
}

export function NotificationsLink({ workspaceId }: { workspaceId: string }) {
  const { t } = useI18n();
  return (
    <Link
      href={`/app/${workspaceId}/settings#notifications`}
      aria-label={t("settings.notifications")}
      className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border hover:bg-muted"
    >
      <Bell aria-hidden="true" className="h-4 w-4" />
    </Link>
  );
}

export function SearchLink({ workspaceId, className = "" }: { workspaceId: string; className?: string }) {
  const { t } = useI18n();
  return (
    <Link
      href={`/app/${workspaceId}/search`}
      className={`inline-flex items-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-sm text-muted-foreground hover:bg-muted ${className}`}
    >
      <Search aria-hidden="true" className="h-4 w-4" />
      {t("nav.search")}
    </Link>
  );
}
