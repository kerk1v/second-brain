"use client";

import { SignIn } from "@clerk/nextjs";
import { useI18n } from "@/lib/i18n";

export function ClerkSignIn() {
  const { t } = useI18n();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("common.appName")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("auth.clerkSubtitle")}</p>
      </div>
      <SignIn routing="hash" />
    </main>
  );
}
