"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ChangeEvent } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import {
  ATTACHMENT_ACCEPT,
  attachmentContentUrl,
  attachmentDownloadUrl,
  attachmentFilesFrom,
  attachmentPreviewUrl,
  ImageUploadError,
  isAllowedAttachmentFile,
  isInlineImageContentType,
  resolveAttachmentContentType,
  summarizeAttachment,
  uploadAttachment,
} from "@/lib/attachments";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { Attachment, Workspace } from "@/lib/types";

const MAX_BYTES = 100 * 1024 * 1024;

interface AttachmentsPanelProps {
  userId: string;
  workspace: Workspace;
  documentId: string;
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function AttachmentsPanel({
  userId,
  workspace,
  documentId,
}: AttachmentsPanelProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";
  const base = `${workspaceEndpoint(workspace.id)}/attachments`;
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [summaryError, setSummaryError] = useState<{ id: string; message: string } | null>(null);
  const [expandedSummaries, setExpandedSummaries] = useState<Set<string>>(new Set());

  const attachmentsQuery = useQuery({
    queryKey: queryKeys.attachments(userId, workspace.id, documentId),
    queryFn: () =>
      apiFetch<Attachment[]>(`${base}?document_id=${encodeURIComponent(documentId)}`),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`${base}/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.attachments(userId, workspace.id, documentId),
      });
    },
  });

  function toggleSummary(attachmentId: string) {
    setExpandedSummaries((current) => {
      const next = new Set(current);
      if (next.has(attachmentId)) next.delete(attachmentId);
      else next.add(attachmentId);
      return next;
    });
  }

  const summaryMutation = useMutation({
    mutationFn: (attachmentId: string) =>
      summarizeAttachment(workspace.id, attachmentId),
    onSuccess: async (_data, attachmentId) => {
      setSummaryError(null);
      // A freshly generated summary expands automatically so it is visible.
      setExpandedSummaries((current) => new Set(current).add(attachmentId));
      await queryClient.invalidateQueries({
        queryKey: queryKeys.attachments(userId, workspace.id, documentId),
      });
    },
    onError: (err, attachmentId) => {
      setSummaryError({
        id: attachmentId,
        message: err instanceof ApiError ? err.problem.detail : t("editor.summaryFailed"),
      });
    },
  });

  async function uploadFile(file: File) {
    setError(null);
    const contentType = resolveAttachmentContentType(file);
    if (!contentType) {
      setError(t("editor.uploadType"));
      return;
    }
    if (file.size > MAX_BYTES) {
      setError(t("editor.uploadTooLarge"));
      return;
    }
    setUploading(true);
    try {
      await uploadAttachment(workspace.id, documentId, file);
      await queryClient.invalidateQueries({
        queryKey: queryKeys.attachments(userId, workspace.id, documentId),
      });
    } catch (err) {
      if (err instanceof ImageUploadError) {
        if (err.code === "unsupported-type") setError(t("editor.uploadType"));
        else if (err.code === "malware-detected") setError(t("editor.uploadMalware"));
        else if (err.code === "scanner-unavailable") {
          setError(t("editor.uploadScannerUnavailable"));
        } else setError(err.message || t("editor.uploadFailed"));
      } else if (err instanceof ApiError) {
        setError(err.problem.detail);
      } else {
        setError(t("editor.uploadFailed"));
      }
    } finally {
      setUploading(false);
    }
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    for (const file of files) void uploadFile(file);
  }

  async function uploadDropped(files: File[]) {
    const rejected = files.filter((file) => !isAllowedAttachmentFile(file));
    if (rejected.length > 0) {
      setError(t("editor.uploadType"));
    }
    for (const file of files) {
      if (isAllowedAttachmentFile(file)) await uploadFile(file);
    }
  }

  function onDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const files = Array.from(event.dataTransfer?.files ?? []);
    const allowed = attachmentFilesFrom(event.dataTransfer);
    if (files.length > 0 && allowed.length === 0) {
      setError(t("editor.uploadType"));
      return;
    }
    if (allowed.length > 0) void uploadDropped(allowed);
    else void uploadDropped(files);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("editor.attachments")}
          <Help helpKey="help.editorAttachments" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {attachmentsQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("editor.attachmentsLoading")}
          </p>
        ) : null}
        {attachmentsQuery.data && attachmentsQuery.data.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("editor.noAttachments")}</p>
        ) : null}
        <ul className="flex flex-col divide-y divide-border">
          {(attachmentsQuery.data ?? []).map((attachment) => (
            <li key={attachment.id} className="flex flex-col gap-2 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-col">
                  <span className="text-sm font-medium">{attachment.filename}</span>
                  <span className="text-xs text-muted-foreground">
                    {formatSize(attachment.size_bytes)} · {attachment.status}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  {attachment.status === "ready" ? (
                    <a
                      href={attachmentDownloadUrl(workspace.id, attachment.id)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sm underline"
                    >
                      {t("editor.download")}
                    </a>
                  ) : null}
                  {canWrite ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t("editor.deleteAttachment", {
                        name: attachment.filename,
                      })}
                      onClick={() => deleteMutation.mutate(attachment.id)}
                      disabled={deleteMutation.isPending}
                    >
                      {t("common.delete")}
                    </Button>
                  ) : null}
                </div>
              </div>
              {attachment.status === "ready" &&
              (attachment.has_preview || isInlineImageContentType(attachment.content_type)) ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={
                    attachment.has_preview
                      ? attachmentPreviewUrl(workspace.id, attachment.id)
                      : attachmentContentUrl(workspace.id, attachment.id)
                  }
                  alt={attachment.filename}
                  className="h-auto max-h-48 w-auto max-w-full self-start rounded-md border border-border object-contain"
                />
              ) : null}
              {attachment.summarizable && attachment.status === "ready" ? (
                (() => {
                  const hasSummaryContent = Boolean(attachment.summary);
                  const hasSummaryResult =
                    hasSummaryContent || attachment.summary_status === "failed";
                  const summaryExpanded = expandedSummaries.has(attachment.id);
                  const summaryPanelId = `attachment-summary-${attachment.id}`;
                  return (
                    <div className="flex flex-col gap-2 rounded-md border border-border bg-background p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="flex items-center gap-1 text-sm font-medium">
                          {t("editor.summaryTitle")}
                          <Help helpKey="help.attachmentSummary" />
                        </span>
                        <div className="flex flex-wrap items-center gap-2">
                          {hasSummaryResult ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-expanded={summaryExpanded}
                              aria-controls={summaryPanelId}
                              onClick={() => toggleSummary(attachment.id)}
                            >
                              {summaryExpanded
                                ? t("editor.hideSummary")
                                : t("editor.showSummary")}
                            </Button>
                          ) : null}
                          {canWrite ? (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => summaryMutation.mutate(attachment.id)}
                              disabled={
                                summaryMutation.isPending &&
                                summaryMutation.variables === attachment.id
                              }
                            >
                              {summaryMutation.isPending &&
                              summaryMutation.variables === attachment.id
                                ? t("editor.summarizing")
                                : attachment.summary
                                  ? t("editor.regenerateSummary")
                                  : t("editor.summarizeDocument")}
                            </Button>
                          ) : null}
                        </div>
                      </div>
                      {hasSummaryResult && summaryExpanded ? (
                        <div id={summaryPanelId} className="flex flex-col gap-2">
                          {hasSummaryContent ? (
                            <>
                              <p className="whitespace-pre-line text-sm">
                                {attachment.summary}
                              </p>
                              {attachment.summary_provider &&
                              attachment.summary_model ? (
                                <p className="text-xs text-muted-foreground">
                                  {t("editor.summaryModel", {
                                    provider: attachment.summary_provider,
                                    model: attachment.summary_model,
                                  })}
                                </p>
                              ) : null}
                            </>
                          ) : (
                            <p className="text-xs text-muted-foreground">
                              {t("editor.summaryFailed")}
                            </p>
                          )}
                        </div>
                      ) : null}
                      {summaryError?.id === attachment.id ? (
                        <p role="alert" className="text-sm text-destructive">
                          {summaryError.message}
                        </p>
                      ) : null}
                    </div>
                  );
                })()
              ) : null}
            </li>
          ))}
        </ul>
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        {canWrite ? (
          <div
            role="group"
            aria-label={t("editor.dropFiles")}
            data-dragging={dragging ? "true" : "false"}
            onDragOver={(event) => {
              if (Array.from(event.dataTransfer?.types ?? []).includes("Files")) {
                event.preventDefault();
                setDragging(true);
              }
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={
              dragging
                ? "flex flex-col gap-1 rounded-md border-2 border-dashed border-primary bg-primary/10 p-3"
                : "flex flex-col gap-1 rounded-md border-2 border-dashed border-border p-3"
            }
          >
            <p className="text-sm font-medium">{t("editor.dropFiles")}</p>
            <div className="flex flex-wrap items-center gap-3">
              <label className="text-sm" htmlFor="attachment-upload">
                {t("editor.dropFilesHint")}
              </label>
              <input
                id="attachment-upload"
                type="file"
                multiple
                accept={ATTACHMENT_ACCEPT}
                onChange={onFileChange}
                disabled={uploading}
                aria-label={t("editor.upload")}
                className="text-sm"
              />
              {uploading ? (
                <span role="status" className="text-xs text-muted-foreground">
                  {t("editor.uploading")}
                </span>
              ) : null}
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
