"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Help } from "@/components/help";
import { Card, CardContent } from "@/components/ui/card";
import { LanguageSelect } from "@/components/language-select";
import { apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { AdminAuditEvent } from "@/lib/types";

export function AdminAuditView() {
  const { t } = useI18n();
  const auditQuery = useQuery({
    queryKey: ["admin-audit"],
    queryFn: () => apiFetch<{ items: AdminAuditEvent[] }>("/v1/admin/audit?limit=50"),
  });
  const audit = auditQuery.data?.items ?? [];

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold">
            {t("admin.audit")}
            <Help helpKey="help.adminAudit" />
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("admin.auditSubtitle")}</p>
        </div>
        <div className="flex items-center gap-3">
          <LanguageSelect />
          <Link
            href="/admin"
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            {t("adminSupport.backToAdmin")}
          </Link>
        </div>
      </div>

      <Card>
        <CardContent className="pt-5">
          {auditQuery.isLoading ? (
            <p role="status" className="text-sm text-muted-foreground">
              {t("common.loading")}
            </p>
          ) : null}
          {auditQuery.isError ? (
            <p role="alert" className="text-sm text-destructive">
              {t("admin.loadFailed")}
            </p>
          ) : null}
          {!auditQuery.isLoading && !auditQuery.isError && audit.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("admin.noAudit")}</p>
          ) : null}
          {audit.length > 0 ? (
            <ul
              aria-label={t("admin.audit")}
              className="flex flex-col divide-y divide-border text-sm"
            >
              {audit.map((event) => (
                <li key={event.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span>
                    <span className="font-medium">{event.action}</span>{" "}
                    <span className="text-muted-foreground">
                      ({event.target_type}
                      {event.target_id ? ` ${event.target_id}` : ""})
                    </span>
                  </span>
                  <span className="text-xs text-muted-foreground">{event.created_at}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </CardContent>
      </Card>
    </main>
  );
}
