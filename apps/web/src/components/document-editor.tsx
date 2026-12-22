"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AttachmentsPanel } from "@/components/attachments-panel";
import { Help } from "@/components/help";
import { ShareLinksPanel } from "@/components/share-links-panel";
import { TagSuggestions } from "@/components/tag-suggestions";
import { BacklinksPanel } from "@/components/backlinks-panel";
import { VersionsPanel } from "@/components/versions-panel";
import { useFocusMode } from "@/components/workspace-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api-client";
import { uploadImageAttachment } from "@/lib/attachments";
import {
  documentEndpoint,
  emptyEditorDoc,
  normalizeEditorDoc,
  queryKeys,
  workspaceEndpoint,
} from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import {
  fetchRealtimeToken,
  type SyncStatus,
} from "@/lib/realtime";
import type {
  DocumentDetail,
  EditorDoc,
  NowResponse,
  Space,
  Workspace,
} from "@/lib/types";

const TiptapSurface = dynamic(
  () => import("@/components/tiptap-surface"),
  {
    ssr: false,
    loading: () => <p className="text-sm text-muted-foreground">Loading...</p>,
  },
);

const CollaborativeSurface = dynamic(
  () => import("@/components/collaborative-surface"),
  {
    ssr: false,
    loading: () => <p className="text-sm text-muted-foreground">Loading...</p>,
  },
);

import type { CollaborativeHandle } from "@/components/collaborative-surface";

type SaveState = "clean" | "unsaved" | "saving" | "saved" | "failed";

interface DocumentEditorProps {
  userId: string;
  workspace: Workspace;
  documentId: string;
}

export function DocumentEditor({
  userId,
  workspace,
  documentId,
}: DocumentEditorProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const focusMode = useFocusMode();
  const canWrite = workspace.role !== "viewer";
  const detailKey = queryKeys.document(userId, workspace.id, documentId);
  const endpoint = documentEndpoint(workspace.id, documentId);

  const documentQuery = useQuery({
    queryKey: detailKey,
    queryFn: () => apiFetch<DocumentDetail>(endpoint),
  });
  const spacesQuery = useQuery({
    queryKey: queryKeys.spaces(userId, workspace.id),
    queryFn: () => apiFetch<Space[]>(`${workspaceEndpoint(workspace.id)}/spaces`),
  });
  const nowQuery = useQuery({
    queryKey: queryKeys.now(userId, workspace.id),
    queryFn: () => apiFetch<NowResponse>(`${workspaceEndpoint(workspace.id)}/now`),
  });

  const [title, setTitle] = useState("");
  const [doc, setDoc] = useState<EditorDoc>(emptyEditorDoc);
  const [tagsText, setTagsText] = useState("");
  const [spaceId, setSpaceId] = useState("");
  const [summary, setSummary] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [archived, setArchived] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [version, setVersion] = useState(1);
  const [saveState, setSaveState] = useState<SaveState>("clean");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [editorKey, setEditorKey] = useState(0);
  const [ready, setReady] = useState(false);
  const [syncStatus, setSyncStatus] = useState<SyncStatus>("connecting");
  const collabHandleRef = useRef<CollaborativeHandle | null>(null);
  const hydrated = useRef(false);
  const savingRef = useRef(false);
  const dirtyDuringSave = useRef(false);

  const realtimeQuery = useQuery({
    queryKey: ["realtime-token", userId, workspace.id, documentId],
    queryFn: () => fetchRealtimeToken(workspace.id, documentId),
    retry: false,
    staleTime: 10 * 60 * 1000,
    enabled: ready,
  });
  const realtime = realtimeQuery.data ?? null;
  const isCollaborative = Boolean(realtime);

  const latest = useRef({
    title,
    doc,
    tagsText,
    spaceId,
    summary,
    sourceUrl,
    archived,
    version,
    saveState,
    documentId,
  });
  useEffect(() => {
    latest.current = {
      title,
      doc,
      tagsText,
      spaceId,
      summary,
      sourceUrl,
      archived,
      version,
      saveState,
      documentId,
    };
  }, [title, doc, tagsText, spaceId, summary, sourceUrl, archived, version, saveState, documentId]);

  const hydrate = useCallback((doc: DocumentDetail) => {
    setTitle(doc.title);
    setDoc(normalizeEditorDoc(doc.content?.doc));
    setTagsText(doc.tags.map((tag) => tag.name).join(", "));
    setSpaceId(doc.space_id ?? "");
    setSummary(doc.summary ?? "");
    setSourceUrl(doc.source_url ?? "");
    setArchived(Boolean(doc.archived_at));
    setVersion(doc.version);
    setSaveState("clean");
    setErrorMessage(null);
    setConflict(false);
    hydrated.current = true;
    setReady(true);
    setEditorKey((key) => key + 1);
  }, []);

  useEffect(() => {
    if (documentQuery.data && !hydrated.current) {
      hydrate(documentQuery.data);
    }
  }, [documentQuery.data, hydrate]);

  const performSave = useCallback(
    async (source: "autosave" | "manual" | "session_end") => {
      if (!canWrite || savingRef.current) return;
      const snapshot = latest.current;
      savingRef.current = true;
      dirtyDuringSave.current = false;
      setSaveState("saving");
      setErrorMessage(null);
      setConflict(false);
      try {
        const tagNames = snapshot.tagsText
          .split(",")
          .map((value) => value.trim())
          .filter(Boolean);
        const updated = await apiFetch<DocumentDetail>(endpoint, {
          method: "PATCH",
          body: JSON.stringify({
            title: snapshot.title,
            content: { schema_version: 2, doc: snapshot.doc },
            expected_version: snapshot.version,
            tag_names: tagNames,
            space_id: snapshot.spaceId || null,
            summary: snapshot.summary || null,
            source_url: snapshot.sourceUrl.trim() || null,
            archived: snapshot.archived,
            save_source: source,
          }),
        });
        latest.current.version = updated.version;
        setVersion(updated.version);
        setTagsText(updated.tags.map((tag) => tag.name).join(", "));
        queryClient.setQueryData(detailKey, updated);
        setSaveState(dirtyDuringSave.current ? "unsaved" : "saved");
        await queryClient.invalidateQueries({
          queryKey: ["documents", userId, workspace.id],
        });
        await queryClient.invalidateQueries({
          queryKey: queryKeys.now(userId, workspace.id),
        });
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          setConflict(true);
          setSaveState("failed");
          setErrorMessage(t("docs.conflict"));
          return;
        }
        setSaveState("failed");
        setErrorMessage(
          err instanceof ApiError ? err.problem.detail : t("docs.retrySave"),
        );
      } finally {
        savingRef.current = false;
      }
    },
    [canWrite, detailKey, endpoint, queryClient, t, userId, workspace.id],
  );

  const performMetadataSave = useCallback(async (): Promise<boolean> => {
    if (!canWrite || savingRef.current) return false;
    const snapshot = latest.current;
    savingRef.current = true;
    setSaveState("saving");
    setErrorMessage(null);
    setConflict(false);
    try {
      const tagNames = snapshot.tagsText
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean);
      const payload = {
        title: snapshot.title,
        tag_names: tagNames,
        space_id: snapshot.spaceId || null,
        summary: snapshot.summary || null,
        source_url: snapshot.sourceUrl.trim() || null,
        archived: snapshot.archived,
        expected_version: snapshot.version,
      };
      let updated: DocumentDetail;
      try {
        updated = await apiFetch<DocumentDetail>(endpoint, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      } catch (err) {
        if (
          err instanceof ApiError &&
          err.status === 409 &&
          typeof err.problem.current_version === "number"
        ) {
          payload.expected_version = err.problem.current_version;
          latest.current.version = err.problem.current_version;
          setVersion(err.problem.current_version);
          updated = await apiFetch<DocumentDetail>(endpoint, {
            method: "PATCH",
            body: JSON.stringify(payload),
          });
        } else {
          throw err;
        }
      }
      latest.current.version = updated.version;
      setVersion(updated.version);
      setTagsText(updated.tags.map((tag) => tag.name).join(", "));
      queryClient.setQueryData(detailKey, updated);
      setSaveState("saved");
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.now(userId, workspace.id),
      });
      return true;
    } catch (err) {
      setSaveState("failed");
      setErrorMessage(
        err instanceof ApiError ? err.problem.detail : t("docs.retrySave"),
      );
      return false;
    } finally {
      savingRef.current = false;
    }
  }, [canWrite, detailKey, endpoint, queryClient, t, userId, workspace.id]);

  const performSaveRef = useRef(performSave);
  const performMetadataSaveRef = useRef(performMetadataSave);
  useEffect(() => {
    performSaveRef.current = performSave;
    performMetadataSaveRef.current = performMetadataSave;
  }, [performSave, performMetadataSave]);

  const runSaveRef = useRef<(source: "autosave" | "manual" | "session_end") => Promise<void>>(
    async () => {},
  );
  useEffect(() => {
    runSaveRef.current = async (source) => {
      if (isCollaborative) {
        await performMetadataSaveRef.current();
      } else {
        await performSaveRef.current(source);
      }
    };
  }, [isCollaborative]);

  useEffect(() => {
    if (!hydrated.current || !canWrite || saveState !== "unsaved") return;
    const timer = setTimeout(() => {
      void runSaveRef.current("autosave");
    }, 800);
    return () => clearTimeout(timer);
  }, [title, doc, tagsText, spaceId, summary, sourceUrl, archived, saveState, canWrite, isCollaborative]);

  useEffect(() => {
    const flush = () => {
      if (!hydrated.current) return;
      if (latest.current.saveState === "unsaved") {
        void runSaveRef.current("session_end");
      }
      if (isCollaborative) {
        void collabHandleRef.current?.snapshot().catch(() => {});
      }
    };
    const onVisibility = () => {
      if (document.visibilityState === "hidden") flush();
    };
    window.addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("pagehide", flush);
      document.removeEventListener("visibilitychange", onVisibility);
      flush();
    };
  }, [isCollaborative]);

  const handleManualSave = useCallback(async () => {
    if (!canWrite) return;
    if (isCollaborative) {
      setSaveState("saving");
      setErrorMessage(null);
      const metadataSaved = await performMetadataSaveRef.current();
      if (!metadataSaved) return;
      try {
        const ack = await collabHandleRef.current?.snapshot();
        if (ack && typeof ack.version === "number") {
          setVersion(ack.version);
          latest.current.version = ack.version;
        }
        setSaveState("saved");
        await queryClient.invalidateQueries({ queryKey: detailKey });
        await queryClient.invalidateQueries({
          queryKey: ["documents", userId, workspace.id],
        });
      } catch {
        setSaveState("failed");
        setErrorMessage(t("realtime.snapshotFailed"));
      }
      return;
    }
    await performSaveRef.current("manual");
  }, [canWrite, detailKey, isCollaborative, queryClient, t, userId, workspace.id]);
  const handleManualSaveRef = useRef(handleManualSave);
  useEffect(() => {
    handleManualSaveRef.current = handleManualSave;
  }, [handleManualSave]);

  function markDirty() {
    if (savingRef.current || saveState === "saving") {
      dirtyDuringSave.current = true;
      return;
    }
    setSaveState("unsaved");
  }

  function addSuggestedTag(name: string) {
    const cleaned = name.trim();
    if (!cleaned) return;
    const current = tagsText
      .split(",")
      .map((value) => value.trim())
      .filter(Boolean);
    if (current.some((tag) => tag.toLowerCase() === cleaned.toLowerCase())) return;
    setTagsText([...current, cleaned].join(", "));
    markDirty();
  }

  async function downloadMarkdown() {
    setExporting(true);
    try {
      const response = await fetch(
        `/api/backend/v1/workspaces/${encodeURIComponent(workspace.id)}/documents/${encodeURIComponent(documentId)}/export/markdown`,
      );
      if (!response.ok) throw new Error("export failed");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${(title.trim() || "note").slice(0, 60)}.md`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch {
      setErrorMessage(t("editor.shareLinkFailed"));
    } finally {
      setExporting(false);
    }
  }

  function reloadLatest() {
    hydrated.current = false;
    setConflict(false);
    setErrorMessage(null);
    setSaveState("clean");
    void documentQuery.refetch();
  }

  function onRestored(doc: DocumentDetail) {
    hydrate(doc);
  }

  const deleteMutation = useMutation({
    mutationFn: () => apiFetch<void>(endpoint, { method: "DELETE" }),
    onSuccess: async () => {
      queryClient.removeQueries({ queryKey: detailKey });
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.now(userId, workspace.id),
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.trash(userId, workspace.id),
      });
      router.push(`/app/${workspace.id}/trash`);
    },
    onError: (error) => {
      setErrorMessage(
        error instanceof ApiError ? error.problem.detail : t("docs.retryDelete"),
      );
    },
  });

  const pinMutation = useMutation({
    mutationFn: (shouldPin: boolean) =>
      apiFetch<void>(
        `${workspaceEndpoint(workspace.id)}/documents/${documentId}/pin`,
        { method: shouldPin ? "PUT" : "DELETE" },
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.now(userId, workspace.id),
      });
    },
  });

  const statusLabel: Record<SaveState, string> = {
    clean: t("docs.noChanges"),
    unsaved: t("docs.unsaved"),
    saving: t("common.saving"),
    saved: t("docs.saved"),
    failed: t("docs.saveFailed"),
  };

  if (documentQuery.isLoading) {
    return (
      <p role="status" className="text-sm text-muted-foreground">
        {t("docs.loadNote")}
      </p>
    );
  }

  if (documentQuery.isError || !documentQuery.data) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p role="alert" className="text-sm text-destructive">
          {documentQuery.error instanceof ApiError
            ? documentQuery.error.problem.detail
            : t("docs.couldNotLoadNote")}
        </p>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => documentQuery.refetch()}>
            {t("common.retry")}
          </Button>
          <Link
            href={`/app/${workspace.id}/notes`}
            className="inline-flex h-10 items-center rounded-md px-4 text-sm font-medium hover:bg-muted"
          >
            {t("docs.backToNotes")}
          </Link>
        </div>
      </div>
    );
  }

  const pinned = Array.isArray(nowQuery.data?.pinned)
    ? nowQuery.data.pinned.some((item) => item.id === documentId)
    : false;
  const pinError = pinMutation.error
    ? pinMutation.error instanceof ApiError
      ? pinMutation.error.problem.detail
      : t("now.pinFailed")
    : null;

  return (
    <div
      className="flex flex-col gap-4"
      onBlur={(event) => {
        if (
          !event.currentTarget.contains(event.relatedTarget as Node | null) &&
          latest.current.saveState === "unsaved"
        ) {
          void runSaveRef.current("autosave");
        }
      }}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          href={`/app/${workspace.id}/notes`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          {t("docs.allNotes")}
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <span
            role="status"
            aria-live="polite"
            className="text-xs text-muted-foreground"
          >
            {statusLabel[saveState]}
            {isCollaborative
              ? ` · ${
                  syncStatus === "synced"
                    ? t("realtime.synced")
                    : syncStatus === "offline"
                      ? t("realtime.offline")
                      : syncStatus === "error"
                        ? t("realtime.error")
                        : t("realtime.connecting")
                }`
              : ""}
          </span>
          {canWrite ? (
            <span className="inline-flex items-center gap-1">
              <Button
                variant="outline"
                size="sm"
                onClick={() => pinMutation.mutate(!pinned)}
                disabled={pinMutation.isPending}
                aria-pressed={pinned}
              >
                {pinned ? t("editor.unpin") : t("editor.pin")}
              </Button>
              <Help helpKey="help.editorPin" />
            </span>
          ) : null}
          {canWrite ? (
            confirmingDelete ? (
              <span className="flex flex-wrap items-center gap-2">
                <span className="text-sm">{t("docs.confirmDelete")}</span>
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={() => deleteMutation.mutate()}
                  disabled={deleteMutation.isPending}
                >
                  {deleteMutation.isPending
                    ? t("docs.deleting")
                    : t("common.delete")}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setConfirmingDelete(false)}
                >
                  {t("common.cancel")}
                </Button>
              </span>
            ) : (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setConfirmingDelete(true)}
              >
                {t("docs.deleteNote")}
              </Button>
            )
          ) : null}
          {canWrite ? (
            <Button
              onClick={() => void handleManualSaveRef.current()}
              disabled={saveState === "saving"}
            >
              {saveState === "saving" ? t("common.saving") : t("common.save")}
            </Button>
          ) : null}
        </div>
      </div>

      {pinError ? (
        <p role="alert" className="text-sm text-destructive">
          {pinError}
        </p>
      ) : null}

      {errorMessage ? (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive"
        >
          <span>{errorMessage}</span>
          {conflict ? (
            <Button size="sm" variant="outline" onClick={reloadLatest}>
              {t("docs.reloadLatest")}
            </Button>
          ) : (
            <Button
              size="sm"
              variant="outline"
              onClick={() => void handleManualSaveRef.current()}
              disabled={saveState === "saving"}
            >
              {t("common.retry")}
            </Button>
          )}
        </div>
      ) : null}

      <div className="flex flex-col gap-4">
        <Card>
          <CardContent className="flex flex-col gap-4">
            <div className="flex flex-col gap-2">
              <label htmlFor="doc-title" className="text-sm font-medium">
                {t("docs.titleLabel")}
              </label>
              <Input
                id="doc-title"
                value={title}
                readOnly={!canWrite}
                onChange={(event) => {
                  setTitle(event.target.value);
                  markDirty();
                }}
                placeholder={t("docs.titlePlaceholder")}
              />
            </div>
            <div className="flex flex-col gap-2">
              <span className="text-sm font-medium">{t("docs.contentLabel")}</span>
              {ready && realtime ? (
                <CollaborativeSurface
                  tenantId={workspace.id}
                  documentId={documentId}
                  userId={userId}
                  realtime={realtime}
                  editable={canWrite && !realtime.readonly}
                  showPresence={!focusMode}
                  ariaLabel={t("docs.contentLabel")}
                  uploadImage={(file) =>
                    uploadImageAttachment(workspace.id, documentId, file)
                  }
                  onChange={(nextDoc) => {
                    setDoc(nextDoc);
                  }}
                  onStatus={setSyncStatus}
                  onReady={(handle) => {
                    collabHandleRef.current = handle;
                  }}
                />
              ) : ready ? (
                <TiptapSurface
                  key={`${documentId}-${editorKey}`}
                  tenantId={workspace.id}
                  documentId={documentId}
                  initialDoc={doc}
                  editable={canWrite}
                  ariaLabel={t("docs.contentLabel")}
                  onChange={(nextDoc) => {
                    setDoc(nextDoc);
                    markDirty();
                  }}
                  uploadImage={(file) =>
                    uploadImageAttachment(workspace.id, documentId, file)
                  }
                />
              ) : null}
            </div>
            {!canWrite ? (
              <p className="text-sm text-muted-foreground">
                {t("workspace.viewOnly")}
              </p>
            ) : null}
            <div className="flex flex-col gap-4 border-t border-border pt-4 sm:flex-row sm:flex-wrap">
              <div className="flex min-w-[12rem] flex-1 flex-col gap-1">
                <div className="flex items-center gap-1">
                  <label htmlFor="doc-space" className="text-sm font-medium">
                    {t("editor.spaceLabel")}
                  </label>
                  <Help helpKey="help.editorSpace" />
                </div>
                <select
                  id="doc-space"
                  value={spaceId}
                  disabled={!canWrite}
                  onChange={(event) => {
                    setSpaceId(event.target.value);
                    markDirty();
                  }}
                  className="h-10 rounded-md border border-border bg-card px-2 text-sm"
                >
                  <option value="">{t("editor.inboxOption")}</option>
                  {(spacesQuery.data ?? []).map((space) => (
                    <option key={space.id} value={space.id}>
                      {space.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex min-w-[12rem] flex-1 flex-col gap-1">
                <div className="flex items-center gap-1">
                  <label htmlFor="doc-tags" className="text-sm font-medium">
                    {t("editor.tagsLabel")}
                  </label>
                  <Help helpKey="help.editorTags" />
                </div>
                <Input
                  id="doc-tags"
                  value={tagsText}
                  readOnly={!canWrite}
                  onChange={(event) => {
                    setTagsText(event.target.value);
                    markDirty();
                  }}
                  placeholder={t("editor.tagsPlaceholder")}
                />
                {canWrite ? (
                  <TagSuggestions
                    key={documentId}
                    workspaceId={workspace.id}
                    documentId={documentId}
                    existingTags={tagsText.split(",")}
                    onAccept={addSuggestedTag}
                  />
                ) : null}
              </div>
            </div>
            <div className="flex flex-col gap-2 border-t border-border pt-4">
              <div className="flex items-center gap-1">
                <label htmlFor="doc-summary" className="text-sm font-medium">
                  {t("editor.summaryLabel")}
                </label>
                <Help helpKey="help.noteSummary" />
              </div>
              <Textarea
                id="doc-summary"
                value={summary}
                readOnly={!canWrite}
                rows={3}
                onChange={(event) => {
                  setSummary(event.target.value);
                  markDirty();
                }}
                placeholder={t("editor.summaryPlaceholder")}
              />
            </div>
            <div className="flex flex-wrap items-end gap-4">
              <div className="flex min-w-[16rem] flex-1 flex-col gap-1">
                <label htmlFor="doc-source-url" className="text-sm font-medium">
                  {t("editor.sourceUrlLabel")}
                </label>
                <Input
                  id="doc-source-url"
                  value={sourceUrl}
                  readOnly={!canWrite}
                  inputMode="url"
                  onChange={(event) => {
                    setSourceUrl(event.target.value);
                    markDirty();
                  }}
                  placeholder={t("editor.sourceUrlPlaceholder")}
                />
              </div>
              {canWrite ? (
                <span className="inline-flex items-center gap-1">
                  <Button
                    variant="outline"
                    size="sm"
                    aria-pressed={archived}
                    onClick={() => {
                      setArchived((value) => !value);
                      markDirty();
                    }}
                  >
                    {archived ? t("editor.unarchive") : t("editor.archive")}
                  </Button>
                  <Help helpKey="help.archive" />
                </span>
              ) : archived ? (
                <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                  {t("editor.archivedBadge")}
                </span>
              ) : null}
              <Button
                variant="outline"
                size="sm"
                disabled={exporting}
                onClick={() => void downloadMarkdown()}
              >
                {t("editor.exportMarkdown")}
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <AttachmentsPanel
          userId={userId}
          workspace={workspace}
          documentId={documentId}
        />
        <div className="flex flex-col gap-4">
          <VersionsPanel
            userId={userId}
            workspace={workspace}
            documentId={documentId}
            currentVersion={version}
            onRestored={onRestored}
          />
          <BacklinksPanel
            userId={userId}
            workspace={workspace}
            documentId={documentId}
          />
          <ShareLinksPanel
            userId={userId}
            workspace={workspace}
            documentId={documentId}
          />
        </div>
      </div>
    </div>
  );
}
