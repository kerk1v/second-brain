"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import { documentEndpoint, queryKeys } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { DocumentDetail, VersionSummary, Workspace } from "@/lib/types";

interface VersionsPanelProps {
  userId: string;
  workspace: Workspace;
  documentId: string;
  currentVersion: number;
  onRestored: (doc: DocumentDetail) => void;
}

export function VersionsPanel({
  userId,
  workspace,
  documentId,
  currentVersion,
  onRestored,
}: VersionsPanelProps) {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";
  const base = documentEndpoint(workspace.id, documentId);

  const versionsQuery = useQuery({
    queryKey: queryKeys.versions(userId, workspace.id, documentId),
    queryFn: () => apiFetch<{ items: VersionSummary[] }>(`${base}/versions`),
  });

  const restoreMutation = useMutation({
    mutationFn: (version: number) =>
      apiFetch<DocumentDetail>(`${base}/versions/${version}/restore`, {
        method: "POST",
        body: JSON.stringify({ expected_version: currentVersion }),
      }),
    onSuccess: async (doc) => {
      queryClient.setQueryData(
        queryKeys.document(userId, workspace.id, documentId),
        doc,
      );
      await queryClient.invalidateQueries({
        queryKey: queryKeys.versions(userId, workspace.id, documentId),
      });
      onRestored(doc);
    },
  });

  function formatTime(value: string): string {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    try {
      return date.toLocaleString(locale === "es" ? "es-ES" : "en-GB", {
        dateStyle: "medium",
        timeStyle: "short",
      });
    } catch {
      return value;
    }
  }

  const error = restoreMutation.error
    ? restoreMutation.error instanceof ApiError
      ? restoreMutation.error.problem.detail
      : t("editor.restoreFailed")
    : null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("editor.versionHistory")}
          <Help helpKey="help.editorVersions" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {versionsQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        ) : null}
        {versionsQuery.data && versionsQuery.data.items.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("editor.noVersions")}</p>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        <ul className="flex flex-col divide-y divide-border">
          {(versionsQuery.data?.items ?? []).map((version) => (
            <li key={version.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <div className="flex flex-col">
                <span className="text-sm font-medium">
                  v{version.version} · {version.title || t("docs.untitled")}
                </span>
                <span className="text-xs text-muted-foreground">
                  {formatTime(version.created_at)} · {version.source}
                </span>
              </div>
              {canWrite && version.version !== currentVersion ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => restoreMutation.mutate(version.version)}
                  disabled={restoreMutation.isPending}
                >
                  {restoreMutation.isPending
                    ? t("editor.restoring")
                    : t("editor.restore")}
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
