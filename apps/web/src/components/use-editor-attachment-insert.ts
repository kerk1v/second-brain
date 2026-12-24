"use client";

import type { Editor } from "@tiptap/react";
import { useState } from "react";
import {
  attachmentEditorNode,
  ImageUploadError,
  resolveAttachmentContentType,
} from "@/lib/attachments";
import type { MessageKey } from "@/lib/messages/en";

export interface InsertedAttachment {
  attachmentId: string;
  filename: string;
  contentType?: string;
  sizeBytes?: number;
}

/** Back-compat alias used by older call sites/tests. */
export type InsertedImage = InsertedAttachment;

export function useEditorAttachmentInsert(
  editor: Editor | null,
  uploadAttachment: (file: File) => Promise<InsertedAttachment>,
) {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<MessageKey | null>(null);

  async function insertFiles(files: File[]): Promise<void> {
    if (!editor || files.length === 0) return;
    setUploading(true);
    setError(null);
    for (const file of files) {
      try {
        const uploaded = await uploadAttachment(file);
        const contentType =
          uploaded.contentType ??
          resolveAttachmentContentType(file) ??
          "application/octet-stream";
        editor
          .chain()
          .focus()
          .insertContent(
            attachmentEditorNode({
              attachmentId: uploaded.attachmentId,
              filename: uploaded.filename,
              contentType,
              sizeBytes: uploaded.sizeBytes ?? file.size,
            }),
          )
          .run();
      } catch (err) {
        if (err instanceof ImageUploadError) {
          if (err.code === "malware-detected") setError("editor.uploadMalware");
          else if (err.code === "scanner-unavailable") {
            setError("editor.uploadScannerUnavailable");
          } else if (err.code === "unsupported-type") setError("editor.uploadType");
          else setError("editor.fileUploadFailed");
        } else {
          setError("editor.fileUploadFailed");
        }
      }
    }
    setUploading(false);
  }

  return { uploading, error, insertFiles };
}

/** Back-compat alias. */
export const useEditorImageInsert = useEditorAttachmentInsert;
