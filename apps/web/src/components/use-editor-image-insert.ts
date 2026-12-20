"use client";

import type { Editor } from "@tiptap/react";
import { useState } from "react";

export interface InsertedImage {
  attachmentId: string;
  filename: string;
}

export function useEditorImageInsert(
  editor: Editor | null,
  uploadImage: (file: File) => Promise<InsertedImage>,
) {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState(false);

  async function insertFiles(files: File[]): Promise<void> {
    if (!editor || files.length === 0) return;
    setUploading(true);
    setError(false);
    for (const file of files) {
      try {
        const { attachmentId, filename } = await uploadImage(file);
        editor
          .chain()
          .focus()
          .insertContent({
            type: "image",
            attrs: {
              attachmentId,
              src: null,
              alt: filename,
              title: filename,
            },
          })
          .run();
      } catch {
        setError(true);
      }
    }
    setUploading(false);
  }

  return { uploading, error, insertFiles };
}
