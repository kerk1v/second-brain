"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ChangeEvent } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import { summarizeAttachment } from "@/lib/attachments";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { Attachment, PresignResponse, Workspace } from "@/lib/types";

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
  const [error, setError] = useState<string | null>(null);
  const [summaryError, setSummaryError] = useState<{ id: string; message: string } | null>(null);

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

  const summaryMutation = useMutation({
    mutationFn: (attachmentId: string) =>
      summarizeAttachment(workspace.id, attachmentId),
    onSuccess: async () => {
      setSummaryError(null);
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
    if (file.size > MAX_BYTES) {
      setError(t("editor.uploadTooLarge"));
      return;
    }
    setUploading(true);
    try {
      const presign = await apiFetch<PresignResponse>(`${base}/presign`, {
        method: "POST",
        body: JSON.stringify({
          filename: file.name,
          content_type: file.type || "application/octet-stream",
          size_bytes: file.size,
          document_id: documentId,
        }),
      });
      const putResponse = await fetch(presign.upload_url, {
        method: "PUT",
        headers: presign.headers,
        body: file,
      });
      if (!putResponse.ok) {
        throw new Error(t("editor.uploadFailed"));
      }
      await apiFetch<Attachment>(`${base}/${presign.attachment_id}/confirm`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.attachments(userId, workspace.id, documentId),
      });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.problem.detail);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError(t("editor.uploadFailed"));
      }
    } finally {
      setUploading(false);
    }
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) void uploadFile(file);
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
                  {attachment.download_url && attachment.status === "ready" ? (
                    <a
                      href={attachment.download_url}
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
              {attachment.preview_url && attachment.content_type.startsWith("image/") ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={attachment.preview_url}
                  alt={attachment.filename}
                  className="max-h-48 w-auto rounded-md border border-border"
                />
              ) : null}
              {attachment.summarizable && attachment.status === "ready" ? (
                <div className="flex flex-col gap-2 rounded-md border border-border bg-background p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex items-center gap-1 text-sm font-medium">
                      {t("editor.summaryTitle")}
                      <Help helpKey="help.attachmentSummary" />
                    </span>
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
                  {attachment.summary ? (
                    <>
                      <p className="whitespace-pre-line text-sm">{attachment.summary}</p>
                      {attachment.summary_provider && attachment.summary_model ? (
                        <p className="text-xs text-muted-foreground">
                          {t("editor.summaryModel", {
                            provider: attachment.summary_provider,
                            model: attachment.summary_model,
                          })}
                        </p>
                      ) : null}
                    </>
                  ) : attachment.summary_status === "failed" ? (
                    <p className="text-xs text-muted-foreground">
                      {t("editor.summaryFailed")}
                    </p>
                  ) : null}
                  {summaryError?.id === attachment.id ? (
                    <p role="alert" className="text-sm text-destructive">
                      {summaryError.message}
                    </p>
                  ) : null}
                </div>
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
          <div className="flex items-center gap-3">
            <label className="text-sm font-medium" htmlFor="attachment-upload">
              {t("editor.upload")}
            </label>
            <input
              id="attachment-upload"
              type="file"
              onChange={onFileChange}
              disabled={uploading}
              className="text-sm"
            />
            {uploading ? (
              <span role="status" className="text-xs text-muted-foreground">
                {t("editor.uploading")}
              </span>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
