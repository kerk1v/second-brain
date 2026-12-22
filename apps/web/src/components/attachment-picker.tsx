"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, type KeyboardEvent } from "react";
import { File as FileIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api-client";
import { attachmentContentUrl } from "@/lib/attachments";
import { workspaceEndpoint } from "@/lib/documents";
import { fileAttachmentIconKind } from "@/lib/file-attachment-icon";
import { useI18n } from "@/lib/i18n";
import type { Attachment } from "@/lib/types";

interface AttachmentPickerProps {
  workspaceId: string;
  documentId: string;
  onSelect: (attachment: Attachment) => void;
  onClose: () => void;
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Pick an attachment already uploaded to this note and insert it in the text. */
export function AttachmentPicker({
  workspaceId,
  documentId,
  onSelect,
  onClose,
}: AttachmentPickerProps) {
  const { t } = useI18n();
  const query = useQuery({
    queryKey: ["attachment-picker", workspaceId, documentId],
    queryFn: () =>
      apiFetch<Attachment[]>(
        `${workspaceEndpoint(workspaceId)}/attachments?document_id=${encodeURIComponent(documentId)}`,
      ),
  });

  useEffect(() => {
    function onKey(event: globalThis.KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
    }
  }

  const attachments = (query.data ?? []).filter(
    (attachment) => attachment.status === "ready" && attachment.document_id === documentId,
  );

  return (
    <div
      role="dialog"
      aria-label={t("editor.attachmentPickerTitle")}
      onKeyDown={onKeyDown}
      className="flex flex-col gap-2 rounded-md border border-border bg-popover p-3 text-popover-foreground shadow-md"
    >
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{t("editor.attachmentPickerTitle")}</h3>
        <Button type="button" variant="ghost" size="sm" onClick={onClose}>
          {t("editor.attachmentPickerClose")}
        </Button>
      </div>
      {query.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("editor.attachmentPickerLoading")}
        </p>
      ) : null}
      {query.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {t("editor.attachmentPickerFailed")}
        </p>
      ) : null}
      {query.data && attachments.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {t("editor.attachmentPickerEmpty")}
        </p>
      ) : null}
      <ul
        role="listbox"
        aria-label={t("editor.attachmentPickerTitle")}
        className="flex max-h-56 flex-col gap-1 overflow-y-auto"
      >
        {attachments.map((attachment) => {
          const kind = fileAttachmentIconKind(attachment.filename, attachment.content_type);
          const isImage = attachment.content_type.startsWith("image/");
          return (
            <li key={attachment.id} role="option" aria-selected={false}>
              <button
                type="button"
                onClick={() => onSelect(attachment)}
                aria-label={t("editor.attachmentPickerInsertNamed", {
                  name: attachment.filename,
                })}
                className="flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-sm hover:bg-muted focus-visible:bg-muted"
              >
                {isImage ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={attachmentContentUrl(workspaceId, attachment.id)}
                    alt=""
                    className="h-8 w-8 shrink-0 rounded-sm border border-border object-cover"
                  />
                ) : (
                  <span
                    aria-hidden="true"
                    className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-sm border border-border text-muted-foreground"
                  >
                    {kind === "file" ? (
                      <FileIcon className="h-4 w-4" />
                    ) : (
                      <span className="text-[10px] font-semibold uppercase">{kind}</span>
                    )}
                  </span>
                )}
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate font-medium">{attachment.filename}</span>
                  <span className="text-xs text-muted-foreground">
                    {formatSize(attachment.size_bytes)}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
