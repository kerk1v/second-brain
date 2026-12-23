"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LanguageSelect } from "@/components/language-select";
import { ApiError, apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

interface Grant {
  id: string;
  user_id: string;
  user_email: string;
  user_name: string;
  reason: string;
  expires_at: string;
  active: boolean;
}

interface DocumentSummary {
  id: string;
  title: string;
  version: number;
  updated_at: string;
  workspace_id: string | null;
  workspace_name: string;
}

interface DocumentDetail {
  id: string;
  title: string;
  plaintext: string;
  version: number;
  updated_at: string;
}

export function BreakGlassView({ grantId }: { grantId: string }) {
  const { t, locale } = useI18n();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["break-glass-documents", grantId],
    queryFn: () =>
      apiFetch<{ grant: Grant; items: DocumentSummary[] }>(
        `/v1/admin/break-glass/${grantId}/documents`,
      ),
  });
  const detailQuery = useQuery({
    queryKey: ["break-glass-document", grantId, selectedId ?? "none"],
    queryFn: () =>
      apiFetch<DocumentDetail>(
        `/v1/admin/break-glass/${grantId}/documents/${selectedId}`,
      ),
    enabled: Boolean(selectedId),
  });

  const grant = listQuery.data?.grant;
  const documents = listQuery.data?.items ?? [];
  const detail = detailQuery.data;
  const missing =
    listQuery.error instanceof ApiError &&
    (listQuery.error.problem.status === 410 || listQuery.error.problem.status === 404);

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-4 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/admin" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
          {t("breakglass.back")}
        </Link>
        <LanguageSelect />
      </div>

      <div>
        <h1 className="text-2xl font-semibold">{t("breakglass.title")}</h1>
        {grant ? (
          <p className="mt-1 text-sm text-muted-foreground">
            {grant.user_name
              ? `${grant.user_name} (${grant.user_email})`
              : grant.user_email}{" "}
            ·{" "}
            {t("breakglass.expires", {
              date: new Date(grant.expires_at).toLocaleString(locale, {
                dateStyle: "medium",
                timeStyle: "short",
              }),
            })}
          </p>
        ) : null}
      </div>

      <p
        role="note"
        className="rounded-lg border border-amber-500/40 bg-amber-50 px-3 py-2 text-sm text-amber-900"
      >
        {t("breakglass.notice")}
      </p>

      {listQuery.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("common.loading")}
        </p>
      ) : null}
      {missing ? (
        <p role="alert" className="text-sm text-destructive">
          {t("breakglass.grantMissing")}
        </p>
      ) : null}
      {listQuery.isError && !missing ? (
        <p role="alert" className="text-sm text-destructive">
          {t("breakglass.loadFailed")}
        </p>
      ) : null}

      {grant ? (
        <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
          <Card>
            <CardHeader>
              <CardTitle>{t("breakglass.documents")}</CardTitle>
            </CardHeader>
            <CardContent>
              {documents.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("breakglass.empty")}</p>
              ) : (
                <ul className="flex flex-col gap-1">
                  {documents.map((doc) => (
                    <li key={doc.id}>
                      <Button
                        variant={selectedId === doc.id ? "default" : "ghost"}
                        size="sm"
                        className="h-auto w-full flex-col items-start justify-start gap-0.5 py-1.5"
                        onClick={() => setSelectedId(doc.id)}
                      >
                        <span className="truncate">{doc.title.trim() || t("docs.untitled")}</span>
                        {doc.workspace_name ? (
                          <span className="truncate text-xs opacity-70">
                            {doc.workspace_name}
                          </span>
                        ) : null}
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>{detail ? detail.title.trim() || t("docs.untitled") : t("breakglass.title")}</CardTitle>
            </CardHeader>
            <CardContent>
              {!selectedId ? (
                <p className="text-sm text-muted-foreground">{t("breakglass.select")}</p>
              ) : null}
              {selectedId && detailQuery.isLoading ? (
                <p role="status" className="text-sm text-muted-foreground">
                  {t("breakglass.reading")}
                </p>
              ) : null}
              {selectedId && detailQuery.isError ? (
                <p role="alert" className="text-sm text-destructive">
                  {t("breakglass.loadFailed")}
                </p>
              ) : null}
              {detail ? (
                <pre className="whitespace-pre-wrap rounded-md bg-muted p-3 text-sm">
                  {detail.plaintext || "—"}
                </pre>
              ) : null}
            </CardContent>
          </Card>
        </div>
      ) : null}
    </main>
  );
}
