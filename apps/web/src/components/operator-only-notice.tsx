"use client";

import Link from "next/link";
import { LanguageSelect } from "@/components/language-select";
import { useI18n } from "@/lib/i18n";

export function OperatorOnlyNotice() {
  const { t } = useI18n();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
      <div className="flex justify-end">
        <LanguageSelect />
      </div>
      <h1 className="text-2xl font-semibold">{t("admin.title")}</h1>
      <p role="alert" className="text-sm text-destructive">
        {t("admin.onlyBody")}
      </p>
      <Link href="/app" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
        {t("admin.backToApp")}
      </Link>
    </main>
  );
}
