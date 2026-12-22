"use client";

import { NodeViewWrapper, type NodeViewProps } from "@tiptap/react";
import {
  BookOpen,
  File as FileIcon,
  FileAudio,
  FileCode,
  FileImage,
  FileSpreadsheet,
  FileText,
  FileVideo,
  Presentation,
} from "lucide-react";
import { attachmentDownloadUrl } from "@/lib/attachments";
import { fileAttachmentIconKind } from "@/lib/file-attachment-icon";
import { useI18n } from "@/lib/i18n";

interface FileAttachmentAttrs {
  attachmentId?: string | null;
  filename?: string | null;
  contentType?: string | null;
  sizeBytes?: number | null;
}

function formatSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function FileAttachmentNodeView({ node, extension }: NodeViewProps) {
  const { t } = useI18n();
  const attrs = node.attrs as FileAttachmentAttrs;
  const tenantId =
    (extension.options as { tenantId?: string | null }).tenantId ?? null;
  const attachmentId =
    typeof attrs.attachmentId === "string" && attrs.attachmentId
      ? attrs.attachmentId
      : null;
  const filename =
    typeof attrs.filename === "string" && attrs.filename.trim()
      ? attrs.filename.trim()
      : "file";
  const contentType = typeof attrs.contentType === "string" ? attrs.contentType : "";
  const sizeBytes = typeof attrs.sizeBytes === "number" ? attrs.sizeBytes : 0;
  const kind = fileAttachmentIconKind(filename, contentType);
  const sizeLabel = formatSize(sizeBytes);
  const href =
    attachmentId && tenantId ? attachmentDownloadUrl(tenantId, attachmentId) : undefined;

  let icon = <FileIcon aria-hidden="true" className="h-6 w-6" />;
  if (kind === "pdf" || kind === "document") {
    icon = <FileText aria-hidden="true" className="h-6 w-6" />;
  } else if (kind === "spreadsheet") {
    icon = <FileSpreadsheet aria-hidden="true" className="h-6 w-6" />;
  } else if (kind === "presentation") {
    icon = <Presentation aria-hidden="true" className="h-6 w-6" />;
  } else if (kind === "audio") {
    icon = <FileAudio aria-hidden="true" className="h-6 w-6" />;
  } else if (kind === "video") {
    icon = <FileVideo aria-hidden="true" className="h-6 w-6" />;
  } else if (kind === "image") {
    icon = <FileImage aria-hidden="true" className="h-6 w-6" />;
  } else if (kind === "code") {
    icon = <FileCode aria-hidden="true" className="h-6 w-6" />;
  } else if (kind === "book") {
    icon = <BookOpen aria-hidden="true" className="h-6 w-6" />;
  }

  const content = (
    <>
      <span className="file-attachment-icon" aria-hidden="true">
        {icon}
      </span>
      <span className="file-attachment-meta">
        <span className="file-attachment-name">{filename}</span>
        <span className="file-attachment-detail">
          {sizeLabel ? `${kind.toUpperCase()} · ${sizeLabel}` : kind.toUpperCase()}
        </span>
      </span>
    </>
  );

  return (
    <NodeViewWrapper as="span" className="file-attachment-wrapper">
      {href ? (
        <a
          href={href}
          className="file-attachment-card"
          data-file-attachment-card=""
          data-kind={kind}
          aria-label={t("editor.downloadAttachment", { name: filename })}
          title={t("editor.downloadAttachment", { name: filename })}
          rel="noopener noreferrer"
        >
          {content}
        </a>
      ) : (
        <span className="file-attachment-card" data-file-attachment-card="" data-kind={kind}>
          {content}
        </span>
      )}
    </NodeViewWrapper>
  );
}
