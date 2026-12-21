"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { RotateCcw, Trash2 } from "lucide-react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import {
  documentEndpoint,
  queryKeys,
  workspaceEndpoint,
} from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { DocumentDetail, TrashListResponse, Workspace } from "@/lib/types";

interface TrashViewProps {
  userId: string;
  workspace: Workspace;
}

function formatDeleted(value: string, locale: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  try {
    return date.toLocaleString(locale === "es" ? "es-ES" : "en-GB", {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return value;
  }
}

export function TrashView({ userId, workspace }: TrashViewProps) {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const canEdit = workspace.role !== "viewer";
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const trashQuery = useQuery({
    queryKey: queryKeys.trash(userId, workspace.id),
    queryFn: () =>
      apiFetch<TrashListResponse>(`${workspaceEndpoint(workspace.id)}/trash`),
    enabled: canEdit,
  });

  async function invalidateAll() {
    await queryClient.invalidateQueries({
      queryKey: queryKeys.trash(userId, workspace.id),
    });
    await queryClient.invalidateQueries({
      queryKey: ["documents", userId, workspace.id],
    });
    await queryClient.invalidateQueries({
      queryKey: queryKeys.now(userId, workspace.id),
    });
  }

  const restoreMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<DocumentDetail>(`${documentEndpoint(workspace.id, id)}/restore`, {
        method: "POST",
      }),
    onSuccess: async () => {
      setError(null);
      await invalidateAll();
    },
    onError: (err) => {
      setError(
        err instanceof ApiError ? err.problem.detail : t("trash.restoreFailed"),
      );
    },
  });

  const purgeMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(
        `${workspaceEndpoint(workspace.id)}/trash/${encodeURIComponent(id)}`,
        { method: "DELETE" },
      ),
    onSuccess: async () => {
      setConfirmingId(null);
      setError(null);
      await invalidateAll();
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.problem.detail : t("trash.deleteFailed"));
    },
  });

  const items = trashQuery.data?.items ?? [];

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold">
            {t("trash.title")}
            <Help helpKey="help.trash" />
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            {t("trash.subtitle")}
          </p>
        </div>
        {canEdit ? (
          <Link
            href={`/app/${workspace.id}/notes`}
            className="text-sm text-muted-foreground underline-offset-4 hover:underline"
          >
            {t("docs.allNotes")}
          </Link>
        ) : null}
      </div>

      {!canEdit ? (
        <p className="text-sm text-muted-foreground">{t("trash.membersOnly")}</p>
      ) : null}

      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}

      {canEdit ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("trash.title")}</CardTitle>
          </CardHeader>
          <CardContent>
            {trashQuery.isLoading ? (
              <p role="status" className="text-sm text-muted-foreground">
                {t("trash.loading")}
              </p>
            ) : null}
            {trashQuery.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {trashQuery.error instanceof ApiError
                  ? trashQuery.error.problem.detail
                  : t("trash.loadFailed")}
              </p>
            ) : null}
            {trashQuery.data && items.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("trash.empty")}</p>
            ) : null}
            {items.length > 0 ? (
              <ul className="flex flex-col divide-y divide-border">
                {items.map((item) => {
                  const title = item.title.trim() || t("docs.untitled");
                  return (
                    <li
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-2 py-3"
                    >
                      <div className="flex min-w-0 flex-1 flex-col gap-1 px-1">
                        <span className="font-medium">{title}</span>
                        <span className="text-xs text-muted-foreground">
                          {t("trash.deletedAt", {
                            when: formatDeleted(item.deleted_at, locale),
                          })}
                        </span>
                      </div>
                      {confirmingId === item.id ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm">
                            {t("trash.confirmDeleteForever")}
                          </span>
                          <Button
                            variant="destructive"
                            size="sm"
                            onClick={() => purgeMutation.mutate(item.id)}
                            disabled={purgeMutation.isPending}
                          >
                            {purgeMutation.isPending
                              ? t("trash.deletingForever")
                              : t("trash.deleteForever")}
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setConfirmingId(null)}
                          >
                            {t("common.cancel")}
                          </Button>
                        </div>
                      ) : (
                        <div className="flex flex-wrap items-center gap-2">
                          <Button
                            variant="outline"
                            size="sm"
                            aria-label={t("trash.restoreNamed", { title })}
                            onClick={() => restoreMutation.mutate(item.id)}
                            disabled={restoreMutation.isPending}
                          >
                            <RotateCcw aria-hidden="true" className="h-4 w-4" />
                            {restoreMutation.isPending && restoreMutation.variables === item.id
                              ? t("trash.restoring")
                              : t("trash.restore")}
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            aria-label={t("trash.deleteForeverNamed", { title })}
                            onClick={() => {
                              setError(null);
                              setConfirmingId(item.id);
                            }}
                          >
                            <Trash2 aria-hidden="true" className="h-4 w-4" />
                            {t("trash.deleteForever")}
                          </Button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
