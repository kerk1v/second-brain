"use client";

import { EditorContent, useEditor } from "@tiptap/react";
import { useEffect, useRef, useState } from "react";
import { EditorToolbar } from "@/components/editor-toolbar";
import { NoteLinkPicker } from "@/components/note-link-picker";
import { buildEditorExtensions } from "@/components/editor-extensions";
import {
  useEditorImageInsert,
  type InsertedImage,
} from "@/components/use-editor-image-insert";
import { imageFilesFrom } from "@/lib/attachments";
import { useI18n } from "@/lib/i18n";
import type { EditorDoc } from "@/lib/types";

export interface TiptapSurfaceProps {
  tenantId: string;
  documentId: string;
  initialDoc: EditorDoc;
  editable: boolean;
  ariaLabel: string;
  placeholder?: string;
  onChange: (doc: EditorDoc) => void;
  uploadImage: (file: File) => Promise<InsertedImage>;
}

export default function TiptapSurface({
  tenantId,
  documentId,
  initialDoc,
  editable,
  ariaLabel,
  placeholder,
  onChange,
  uploadImage,
}: TiptapSurfaceProps) {
  const { t } = useI18n();
  const [linkPickerOpen, setLinkPickerOpen] = useState(false);
  const onChangeRef = useRef(onChange);
  const uploadRef = useRef(uploadImage);
  const initializingRef = useRef(true);
  const initialJsonRef = useRef(JSON.stringify(initialDoc));

  useEffect(() => {
    onChangeRef.current = onChange;
    uploadRef.current = uploadImage;
  }, [onChange, uploadImage]);

  const editor = useEditor({
    extensions: buildEditorExtensions({
      tenantId,
      collaborative: false,
      placeholder: placeholder ?? t("editor.placeholder"),
    }),
    content: initialDoc,
    editable,
    immediatelyRender: false,
    editorProps: {
      attributes: {
        "aria-label": ariaLabel,
        role: "textbox",
        "aria-multiline": "true",
        class: "tiptap-editor-content",
      },
    },
    onUpdate: ({ editor: current }) => {
      const next = current.getJSON() as unknown as EditorDoc;
      if (initializingRef.current) {
        initializingRef.current = false;
        if (JSON.stringify(next) === initialJsonRef.current) return;
      }
      onChangeRef.current(next);
    },
  });

  useEffect(() => {
    editor?.setEditable(editable);
  }, [editor, editable]);

  const { uploading, error, insertFiles } = useEditorImageInsert(editor, (file) =>
    uploadRef.current(file),
  );

  return (
    <div
      className="tiptap-surface flex flex-col gap-2"
      onPaste={(event) => {
        const files = imageFilesFrom(event.clipboardData);
        if (files.length > 0) {
          event.preventDefault();
          void insertFiles(files);
        }
      }}
      onDrop={(event) => {
        const files = imageFilesFrom(event.dataTransfer);
        if (files.length > 0) {
          event.preventDefault();
          void insertFiles(files);
        }
      }}
      onDragOver={(event) => {
        if (Array.from(event.dataTransfer?.types ?? []).includes("Files")) {
          event.preventDefault();
        }
      }}
    >
      {editor ? (
        <EditorToolbar
          editor={editor}
          editable={editable}
          uploading={uploading}
          onImageFiles={(files) => {
            void insertFiles(files);
          }}
          onPickNote={() => setLinkPickerOpen(true)}
        />
      ) : null}
      {linkPickerOpen && editor ? (
        <NoteLinkPicker
          workspaceId={tenantId}
          excludeDocumentId={documentId}
          onClose={() => setLinkPickerOpen(false)}
          onSelect={(doc) => {
            editor
              .chain()
              .focus()
              .insertWikiLink({ documentId: doc.id, title: doc.title.trim() || "Untitled" })
              .run();
            setLinkPickerOpen(false);
          }}
        />
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {t("editor.imageUploadFailed")}
        </p>
      ) : null}
      <EditorContent editor={editor} />
    </div>
  );
}
