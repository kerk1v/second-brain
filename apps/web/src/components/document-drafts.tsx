"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api-client";
import { contentFromPlainText, documentsEndpoint } from "@/lib/documents";
import {
  getOfflineDraft,
  removeOfflineDraft,
  updateOfflineDraft,
  type OfflineDraft,
} from "@/lib/offline-drafts";
import { useI18n } from "@/lib/i18n";
import type { DocumentDetail, Workspace } from "@/lib/types";

interface DraftEditorProps {
  userId: string;
  workspace: Workspace;
  draftId: string;
}

export function DraftEditor({ userId, workspace, draftId }: DraftEditorProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [draft, setDraft] = useState<OfflineDraft | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);

  useEffect(() => {
    // One-time read from localStorage after mount.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setDraft(getOfflineDraft(userId, workspace.id, draftId));
    setLoaded(true);
  }, [draftId, userId, workspace.id]);

  const syncNow = useCallback(async () => {
    const current = draft;
    if (!current || syncing) return;
    if (typeof navigator !== "undefined" && navigator.onLine === false) return;
    setSyncing(true);
    setSyncError(null);
    try {
      const created = await apiFetch<DocumentDetail>(
        documentsEndpoint(workspace.id),
        {
          method: "POST",
          body: JSON.stringify({
            title: current.title,
            content: contentFromPlainText(current.text),
          }),
        },
      );
      removeOfflineDraft(userId, workspace.id, current.id);
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
      await queryClient.invalidateQueries({
        queryKey: ["now", userId, workspace.id],
      });
      router.replace(`/app/${workspace.id}/doc/${created.id}`);
    } catch (err) {
      setSyncError(
        err instanceof ApiError
          ? err.problem.detail
          : t("drafts.syncFailed"),
      );
    } finally {
      setSyncing(false);
    }
  }, [draft, queryClient, router, syncing, t, userId, workspace.id]);

  useEffect(() => {
    const onOnline = () => {
      void syncNow();
    };
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, [syncNow]);

  function editDraft(patch: { title?: string; text?: string }) {
    const updated = updateOfflineDraft(userId, workspace.id, draftId, patch);
    if (updated) setDraft(updated);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    await syncNow();
  }

  if (!loaded) {
    return (
      <p role="status" className="text-sm text-muted-foreground">
        {t("common.loading")}
      </p>
    );
  }

  if (!draft) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p role="alert" className="text-sm text-destructive">
          {t("drafts.notFound")}
        </p>
        <Link
          href={`/app/${workspace.id}/notes`}
          className="text-sm underline"
        >
          {t("docs.backToNotes")}
        </Link>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          href={`/app/${workspace.id}/notes`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          {t("docs.backToNotes")}
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <span role="status" className="text-xs text-muted-foreground">
            {typeof navigator !== "undefined" && navigator.onLine === false
              ? t("drafts.queued")
              : t("drafts.savedLocally")}
          </span>
          <Button type="submit" disabled={syncing}>
            {syncing ? t("drafts.syncing") : t("drafts.syncNow")}
          </Button>
        </div>
      </div>

      {syncError ? (
        <p role="alert" className="text-sm text-destructive">
          {syncError}
        </p>
      ) : null}

      <p className="rounded-md bg-muted px-3 py-2 text-sm text-muted-foreground">
        {t("drafts.queued")}
      </p>

      <Card>
        <CardContent className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            <label htmlFor="draft-title" className="text-sm font-medium">
              {t("drafts.titleLabel")}
            </label>
            <Input
              id="draft-title"
              value={draft.title}
              onChange={(event) => editDraft({ title: event.target.value })}
              placeholder={t("docs.titlePlaceholder")}
            />
          </div>
          <div className="flex flex-col gap-2">
            <label htmlFor="draft-body" className="text-sm font-medium">
              {t("drafts.bodyLabel")}
            </label>
            <Textarea
              id="draft-body"
              value={draft.text}
              rows={16}
              onChange={(event) => editDraft({ text: event.target.value })}
              placeholder={t("docs.bodyPlaceholder")}
            />
          </div>
        </CardContent>
      </Card>
    </form>
  );
}
