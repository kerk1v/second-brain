"use client";

import Link from "next/link";
import { useI18n } from "@/lib/i18n";

export function WorkspaceUnavailable() {
  const { t } = useI18n();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-3 p-6">
      <h1 className="text-2xl font-semibold">{t("workspace.unavailableTitle")}</h1>
      <p className="text-sm text-muted-foreground">{t("workspace.unavailableBody")}</p>
      <Link className="text-sm underline" href="/app">
        {t("workspace.goToWorkspaces")}
      </Link>
    </main>
  );
}
