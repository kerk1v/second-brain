"use client";

import { EditorContent, useEditor } from "@tiptap/react";
import { useEffect, useRef, useState } from "react";
import { EditorToolbar } from "@/components/editor-toolbar";
import { AttachmentPicker } from "@/components/attachment-picker";
import { NoteLinkPicker } from "@/components/note-link-picker";
import { buildEditorExtensions } from "@/components/editor-extensions";
import {
  useEditorAttachmentInsert,
  type InsertedAttachment,
} from "@/components/use-editor-attachment-insert";
import { attachmentEditorNode, attachmentFilesFrom } from "@/lib/attachments";
import { useI18n } from "@/lib/i18n";
import type { EditorDoc } from "@/lib/types";

function stripNullAttrs(node: unknown): unknown {
  if (Array.isArray(node)) return node.map(stripNullAttrs);
  if (node && typeof node === "object") {
    const source = node as Record<string, unknown>;
    const result: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(source)) {
      if (value === null) continue;
      if (key === "attrs" && value && typeof value === "object") {
        const attrs = Object.fromEntries(
          Object.entries(value as Record<string, unknown>).filter(
            ([, attrValue]) => attrValue !== null,
          ),
        );
        if (Object.keys(attrs).length > 0) {
          result[key] = attrs;
        }
      } else {
        result[key] = stripNullAttrs(value);
      }
    }
    return result;
  }
  return node;
}

export interface TiptapSurfaceProps {
  tenantId: string;
  documentId: string;
  initialDoc: EditorDoc;
  editable: boolean;
  ariaLabel: string;
  placeholder?: string;
  onChange: (doc: EditorDoc) => void;
  uploadAttachment: (file: File) => Promise<InsertedAttachment>;
}

export default function TiptapSurface({
  tenantId,
  documentId,
  initialDoc,
  editable,
  ariaLabel,
  placeholder,
  onChange,
  uploadAttachment,
}: TiptapSurfaceProps) {
  const { t } = useI18n();
  const [linkPickerOpen, setLinkPickerOpen] = useState(false);
  const [attachmentPickerOpen, setAttachmentPickerOpen] = useState(false);
  const onChangeRef = useRef(onChange);
  const uploadRef = useRef(uploadAttachment);
  const initializingRef = useRef(true);
  const initialJsonRef = useRef(JSON.stringify(stripNullAttrs(initialDoc)));

  useEffect(() => {
    onChangeRef.current = onChange;
    uploadRef.current = uploadAttachment;
  }, [onChange, uploadAttachment]);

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
        if (JSON.stringify(stripNullAttrs(next)) === initialJsonRef.current) return;
      }
      onChangeRef.current(next);
    },
  });

  useEffect(() => {
    editor?.setEditable(editable);
  }, [editor, editable]);

  const { uploading, error, insertFiles } = useEditorAttachmentInsert(editor, (file) =>
    uploadRef.current(file),
  );

  return (
    <div
      className="tiptap-surface flex flex-col gap-2"
      onPaste={(event) => {
        const files = attachmentFilesFrom(event.clipboardData);
        if (files.length > 0) {
          event.preventDefault();
          void insertFiles(files);
        }
      }}
      onDrop={(event) => {
        const files = attachmentFilesFrom(event.dataTransfer);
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
          onFiles={(files) => {
            void insertFiles(files);
          }}
          onPickNote={() => setLinkPickerOpen(true)}
          onPickAttachment={() => setAttachmentPickerOpen(true)}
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
      {attachmentPickerOpen && editor ? (
        <AttachmentPicker
          workspaceId={tenantId}
          documentId={documentId}
          onClose={() => setAttachmentPickerOpen(false)}
          onSelect={(attachment) => {
            editor
              .chain()
              .focus()
              .insertContent(
                attachmentEditorNode({
                  attachmentId: attachment.id,
                  filename: attachment.filename,
                  contentType: attachment.content_type,
                  sizeBytes: attachment.size_bytes,
                }),
              )
              .run();
            setAttachmentPickerOpen(false);
          }}
        />
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {t("editor.fileUploadFailed")}
        </p>
      ) : null}
      <EditorContent editor={editor} />
    </div>
  );
}
