"use client";

import type { Editor } from "@tiptap/react";
import { useState } from "react";
import { EDITOR_IMAGE_TYPES, resolveAttachmentContentType } from "@/lib/attachments";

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
  const [error, setError] = useState(false);

  async function insertFiles(files: File[]): Promise<void> {
    if (!editor || files.length === 0) return;
    setUploading(true);
    setError(false);
    for (const file of files) {
      try {
        const uploaded = await uploadAttachment(file);
        const contentType =
          uploaded.contentType ??
          resolveAttachmentContentType(file) ??
          "application/octet-stream";
        if (EDITOR_IMAGE_TYPES.has(contentType)) {
          editor
            .chain()
            .focus()
            .insertContent({
              type: "image",
              attrs: {
                attachmentId: uploaded.attachmentId,
                src: null,
                alt: uploaded.filename,
                title: uploaded.filename,
              },
            })
            .run();
        } else {
          editor
            .chain()
            .focus()
            .insertContent({
              type: "fileAttachment",
              attrs: {
                attachmentId: uploaded.attachmentId,
                filename: uploaded.filename,
                contentType,
                sizeBytes: uploaded.sizeBytes ?? file.size,
              },
            })
            .run();
        }
      } catch {
        setError(true);
      }
    }
    setUploading(false);
  }

  return { uploading, error, insertFiles };
}

/** Back-compat alias. */
export const useEditorImageInsert = useEditorAttachmentInsert;
