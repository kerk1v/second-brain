"use client";

import { useCallback, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import {
  contentFromPlainText,
  documentEndpoint,
  documentsEndpoint,
  queryKeys,
} from "@/lib/documents";
import {
  createOfflineDraft,
  listOfflineDrafts,
  subscribeOfflineDrafts,
  syncOfflineDrafts,
  type OfflineDraft,
} from "@/lib/offline-drafts";
import { useI18n } from "@/lib/i18n";
import type {
  DocumentDetail,
  DocumentListResponse,
  DocumentSummary,
  SpaceKind,
  SpaceStatus,
  Workspace,
} from "@/lib/types";

interface DocumentsPanelProps {
  userId: string;
  workspace: Workspace;
  scope?: "all" | "inbox";
  spaceId?: string | null;
  titleKey?: "docs.title" | "inbox.title";
  subtitleKey?: "docs.subtitle" | "inbox.subtitle";
  emptyKey?: "docs.empty" | "inbox.empty";
  showCreate?: boolean;
  archived?: "exclude" | "include" | "only";
  hasSummary?: boolean | null;
  spaceKind?: SpaceKind | null;
  spaceStatus?: SpaceStatus | null;
}

function formatTime(value: string, locale: string): string {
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

export function DocumentsPanel({
  userId,
  workspace,
  scope = "all",
  spaceId = null,
  titleKey = "docs.title",
  subtitleKey = "docs.subtitle",
  emptyKey = "docs.empty",
  showCreate = true,
  archived = "exclude",
  hasSummary = null,
  spaceKind = null,
  spaceStatus = null,
}: DocumentsPanelProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t, locale } = useI18n();
  const canWrite = workspace.role !== "viewer";
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [confirmingDeleteId, setConfirmingDeleteId] = useState<string | null>(null);
  const [deletedNote, setDeletedNote] = useState<{ id: string; title: string } | null>(
    null,
  );
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<OfflineDraft[]>([]);
  const params = new URLSearchParams();
  if (scope === "inbox") params.set("scope", "inbox");
  if (spaceId) params.set("space_id", spaceId);
  if (archived !== "exclude") params.set("archived", archived);
  if (hasSummary === true) params.set("has_summary", "true");
  if (hasSummary === false) params.set("has_summary", "false");
  if (spaceKind) params.set("space_kind", spaceKind);
  if (spaceStatus) params.set("space_status", spaceStatus);
  const queryString = params.toString();
  const endpoint = `${documentsEndpoint(workspace.id)}${queryString ? `?${queryString}` : ""}`;

  const documentsQuery = useQuery({
    queryKey: ["documents", userId, workspace.id, queryString],
    queryFn: () => apiFetch<DocumentListResponse>(endpoint),
  });

  const refreshDrafts = useCallback(() => {
    setDrafts(listOfflineDrafts(userId, workspace.id));
  }, [userId, workspace.id]);

  useEffect(() => {
    // Initial read from localStorage (external store) after mount.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    refreshDrafts();
    return subscribeOfflineDrafts(refreshDrafts);
  }, [refreshDrafts]);

  const syncDrafts = useCallback(async () => {
    if (typeof navigator !== "undefined" && navigator.onLine === false) return;
    const result = await syncOfflineDrafts(
      userId,
      workspace.id,
      async (draft) => {
        const created = await apiFetch<DocumentDetail>(
          documentsEndpoint(workspace.id),
          {
            method: "POST",
            body: JSON.stringify({
              title: draft.title,
              content: contentFromPlainText(draft.text),
            }),
          },
        );
        return created;
      },
    );
    if (result.synced.length > 0) {
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
    }
  }, [queryClient, userId, workspace.id]);

  useEffect(() => {
    const onOnline = () => {
      void syncDrafts();
    };
    window.addEventListener("online", onOnline);
    if (drafts.length > 0) void syncDrafts();
    return () => window.removeEventListener("online", onOnline);
  }, [drafts.length, syncDrafts]);

  const deleteMutation = useMutation({
    mutationFn: (doc: DocumentSummary) =>
      apiFetch<void>(documentEndpoint(workspace.id, doc.id), { method: "DELETE" }),
    onSuccess: async (_data, doc) => {
      setConfirmingDeleteId(null);
      setDeleteError(null);
      setDeletedNote({ id: doc.id, title: doc.title });
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.now(userId, workspace.id),
      });
    },
    onError: (error) => {
      setDeleteError(
        error instanceof ApiError ? error.problem.detail : t("docs.deleteFailed"),
      );
    },
  });

  const restoreMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<DocumentDetail>(`${documentEndpoint(workspace.id, id)}/restore`, {
        method: "POST",
      }),
    onSuccess: async () => {
      setDeletedNote(null);
      setDeleteError(null);
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.now(userId, workspace.id),
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.trash(userId, workspace.id),
      });
    },
    onError: (error) => {
      setDeleteError(
        error instanceof ApiError ? error.problem.detail : t("docs.movedToTrash", {
          title: deletedNote?.title.trim() || t("docs.untitled"),
        }),
      );
    },
  });

  function createLocalDraft() {
    const draft = createOfflineDraft(userId, workspace.id);
    refreshDrafts();
    router.push(`/app/${workspace.id}/draft/${draft.id}`);
  }

  async function handleNewNote() {
    setCreateError(null);
    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      createLocalDraft();
      return;
    }
    setCreating(true);
    try {
      const created = await apiFetch<DocumentDetail>(
        documentsEndpoint(workspace.id),
        {
          method: "POST",
          body: JSON.stringify({
            title: "",
            space_id: spaceId || undefined,
          }),
        },
      );
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
      router.push(`/app/${workspace.id}/doc/${created.id}`);
    } catch (err) {
      if (err instanceof TypeError) {
        createLocalDraft();
      } else {
        setCreateError(
          err instanceof ApiError ? err.problem.detail : t("docs.createFailed"),
        );
      }
    } finally {
      setCreating(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{t(titleKey)}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t(subtitleKey)}</p>
        </div>
        {showCreate ? (
          <Button
            onClick={() => void handleNewNote()}
            disabled={!canWrite || creating}
          >
            <Plus aria-hidden="true" className="h-4 w-4" />
            {creating ? t("docs.creating") : t("docs.newNote")}
          </Button>
        ) : null}
      </div>

      {!canWrite ? (
        <p className="text-sm text-muted-foreground">{t("workspace.viewOnly")}</p>
      ) : null}

      {createError ? (
        <p role="alert" className="text-sm text-destructive">
          {createError}
        </p>
      ) : null}

      {deleteError ? (
        <p role="alert" className="text-sm text-destructive">
          {deleteError}
        </p>
      ) : null}

      {deletedNote ? (
        <div
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-muted px-3 py-2 text-sm"
        >
          <span>
            {t("docs.movedToTrash", {
              title: deletedNote.title.trim() || t("docs.untitled"),
            })}
          </span>
          <Button
            variant="outline"
            size="sm"
            onClick={() => restoreMutation.mutate(deletedNote.id)}
            disabled={restoreMutation.isPending}
          >
            {t("docs.undo")}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setDeletedNote(null)}
          >
            {t("docs.dismiss")}
          </Button>
        </div>
      ) : null}

      {drafts.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("drafts.title")}</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="flex flex-col divide-y divide-border">
              {drafts.map((draft) => (
                <li key={draft.id}>
                  <Link
                    href={`/app/${workspace.id}/draft/${draft.id}`}
                    className="flex flex-col gap-1 rounded-sm px-2 py-3 hover:bg-muted focus-visible:bg-muted"
                  >
                    <span className="font-medium">
                      {draft.title.trim() || t("docs.untitled")}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {t("drafts.queued")}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{t(titleKey)}</CardTitle>
        </CardHeader>
        <CardContent>
          {documentsQuery.isLoading ? (
            <p className="text-sm text-muted-foreground" role="status">
              {t("docs.loading")}
            </p>
          ) : null}

          {documentsQuery.isError ? (
            <div className="flex flex-col items-start gap-3">
              <p role="alert" className="text-sm text-destructive">
                {documentsQuery.error instanceof ApiError
                  ? documentsQuery.error.problem.detail
                  : t("docs.loadFailed")}
              </p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => documentsQuery.refetch()}
              >
                {t("common.retry")}
              </Button>
            </div>
          ) : null}

          {documentsQuery.data && documentsQuery.data.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t(emptyKey)}</p>
          ) : null}

          {documentsQuery.data && documentsQuery.data.items.length > 0 ? (
            <ul className="flex flex-col divide-y divide-border">
              {documentsQuery.data.items.map((doc) => {
                const title = doc.title.trim() || t("docs.untitled");
                return (
                  <li
                    key={doc.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2"
                  >
                    <Link
                      href={`/app/${workspace.id}/doc/${doc.id}`}
                      className="flex min-w-0 flex-1 flex-col gap-1 rounded-sm px-2 py-1 hover:bg-muted focus-visible:bg-muted"
                    >
                      <span className="flex flex-wrap items-center gap-2 font-medium">
                        <span>{title}</span>
                        {doc.archived_at ? (
                          <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-normal text-muted-foreground">
                            {t("docs.archivedBadge")}
                          </span>
                        ) : null}
                        {doc.summary && doc.summary.trim() ? (
                          <span className="rounded-full bg-accent px-2 py-0.5 text-[11px] font-normal text-accent-foreground">
                            {t("editor.summaryTitle")}
                          </span>
                        ) : null}
                      </span>
                      {doc.summary && doc.summary.trim() ? (
                        <span className="line-clamp-2 text-xs text-muted-foreground">
                          {doc.summary}
                        </span>
                      ) : null}
                      <span className="text-xs text-muted-foreground">
                        {t("docs.updated", {
                          when: formatTime(doc.updated_at, locale),
                        })}
                      </span>
                    </Link>
                    {canWrite ? (
                      confirmingDeleteId === doc.id ? (
                        <div className="flex flex-wrap items-center gap-2 px-2">
                          <span className="text-sm">{t("docs.confirmDelete")}</span>
                          <Button
                            variant="destructive"
                            size="sm"
                            onClick={() => deleteMutation.mutate(doc)}
                            disabled={deleteMutation.isPending}
                          >
                            {deleteMutation.isPending
                              ? t("docs.deleting")
                              : t("common.delete")}
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setConfirmingDeleteId(null)}
                          >
                            {t("common.cancel")}
                          </Button>
                        </div>
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={t("docs.deleteNamed", { title })}
                          onClick={() => {
                            setDeleteError(null);
                            setConfirmingDeleteId(doc.id);
                          }}
                        >
                          {t("docs.deleteNote")}
                        </Button>
                      )
                    ) : null}
                  </li>
                );
              })}
            </ul>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
