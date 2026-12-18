"use client";

import { useCallback, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import { contentFromPlainText, documentsEndpoint } from "@/lib/documents";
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
}: DocumentsPanelProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t, locale } = useI18n();
  const canWrite = workspace.role !== "viewer";
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<OfflineDraft[]>([]);
  const params = new URLSearchParams();
  if (scope === "inbox") params.set("scope", "inbox");
  if (spaceId) params.set("space_id", spaceId);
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
              {documentsQuery.data.items.map((doc) => (
                <li key={doc.id}>
                  <Link
                    href={`/app/${workspace.id}/doc/${doc.id}`}
                    className="flex flex-col gap-1 rounded-sm px-2 py-3 hover:bg-muted focus-visible:bg-muted"
                  >
                    <span className="font-medium">
                      {doc.title.trim() || t("docs.untitled")}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {t("docs.updated", { when: formatTime(doc.updated_at, locale) })}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
