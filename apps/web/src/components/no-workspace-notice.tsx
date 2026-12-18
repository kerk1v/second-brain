"use client";

import { useI18n } from "@/lib/i18n";

export function NoWorkspaceNotice({ email }: { email: string }) {
  const { t } = useI18n();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">{t("common.appName")}</h1>
      <p className="text-sm text-muted-foreground">{t("auth.noWorkspace", { email })}</p>
    </main>
  );
}
