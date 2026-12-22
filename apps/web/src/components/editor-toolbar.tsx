"use client";

import type { Editor } from "@tiptap/react";
import { useEditorState } from "@tiptap/react";
import { AlignCenter, AlignLeft, AlignRight } from "lucide-react";
import { useRef, type ChangeEvent } from "react";
import { Button } from "@/components/ui/button";
import { ATTACHMENT_ACCEPT } from "@/lib/attachments";
import { useI18n } from "@/lib/i18n";

interface EditorToolbarProps {
  editor: Editor;
  editable: boolean;
  uploading: boolean;
  onFiles: (files: File[]) => void;
  onPickNote: () => void;
  onPickAttachment: () => void;
}

function ToolbarButton({
  label,
  pressed,
  disabled,
  onClick,
  children,
}: {
  label: string;
  pressed?: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <Button
      type="button"
      variant={pressed ? "outline" : "ghost"}
      size="sm"
      aria-label={label}
      aria-pressed={pressed}
      disabled={disabled}
      onClick={onClick}
      title={label}
      className="h-8 min-w-8 px-2 text-xs"
    >
      {children}
    </Button>
  );
}

export function EditorToolbar({
  editor,
  editable,
  uploading,
  onFiles,
  onPickNote,
  onPickAttachment,
}: EditorToolbarProps) {
  const { t } = useI18n();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const state = useEditorState({
    editor,
    selector: ({ editor: current }) => ({
      bold: current.isActive("bold"),
      italic: current.isActive("italic"),
      underline: current.isActive("underline"),
      strike: current.isActive("strike"),
      code: current.isActive("code"),
      highlight: current.isActive("highlight"),
      h1: current.isActive("heading", { level: 1 }),
      h2: current.isActive("heading", { level: 2 }),
      h3: current.isActive("heading", { level: 3 }),
      bulletList: current.isActive("bulletList"),
      orderedList: current.isActive("orderedList"),
      taskList: current.isActive("taskList"),
      blockquote: current.isActive("blockquote"),
      codeBlock: current.isActive("codeBlock"),
      link: current.isActive("link"),
      alignLeft: current.isActive({ textAlign: "left" }),
      alignCenter: current.isActive({ textAlign: "center" }),
      alignRight: current.isActive({ textAlign: "right" }),
      canUndo: current.can().undo(),
      canRedo: current.can().redo(),
    }),
  });

  function setLink() {
    const previous = (editor.getAttributes("link").href as string | undefined) ?? "";
    const value = window.prompt(t("editor.linkPrompt"), previous);
    if (value === null) return;
    const href = value.trim();
    if (!href) {
      editor.chain().focus().extendMarkRange("link").unsetLink().run();
      return;
    }
    editor.chain().focus().extendMarkRange("link").setLink({ href }).run();
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (files.length > 0) onFiles(files);
  }

  if (!editable) return null;

  return (
    <div
      role="toolbar"
      aria-label={t("editor.toolbar")}
      className="flex flex-wrap items-center gap-1 rounded-md border border-border bg-card p-1"
    >
      <ToolbarButton
        label={t("editor.bold")}
        pressed={state?.bold}
        onClick={() => editor.chain().focus().toggleBold().run()}
      >
        <strong>B</strong>
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.italic")}
        pressed={state?.italic}
        onClick={() => editor.chain().focus().toggleItalic().run()}
      >
        <em>I</em>
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.underline")}
        pressed={state?.underline}
        onClick={() => editor.chain().focus().toggleUnderline().run()}
      >
        <u>U</u>
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.strikethrough")}
        pressed={state?.strike}
        onClick={() => editor.chain().focus().toggleStrike().run()}
      >
        <s>S</s>
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.highlight")}
        pressed={state?.highlight}
        onClick={() => editor.chain().focus().toggleHighlight().run()}
      >
        <mark className="rounded-sm bg-accent px-0.5 text-current">H</mark>
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.inlineCode")}
        pressed={state?.code}
        onClick={() => editor.chain().focus().toggleCode().run()}
      >
        {"</>"}
      </ToolbarButton>
      <span aria-hidden="true" className="mx-1 h-5 w-px bg-border" />
      <ToolbarButton
        label={t("editor.heading1")}
        pressed={state?.h1}
        onClick={() =>
          editor.chain().focus().toggleHeading({ level: 1 }).run()
        }
      >
        H1
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.heading2")}
        pressed={state?.h2}
        onClick={() =>
          editor.chain().focus().toggleHeading({ level: 2 }).run()
        }
      >
        H2
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.heading3")}
        pressed={state?.h3}
        onClick={() =>
          editor.chain().focus().toggleHeading({ level: 3 }).run()
        }
      >
        H3
      </ToolbarButton>
      <span aria-hidden="true" className="mx-1 h-5 w-px bg-border" />
      <ToolbarButton
        label={t("editor.bulletList")}
        pressed={state?.bulletList}
        onClick={() => editor.chain().focus().toggleBulletList().run()}
      >
        • List
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.orderedList")}
        pressed={state?.orderedList}
        onClick={() => editor.chain().focus().toggleOrderedList().run()}
      >
        1. List
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.taskList")}
        pressed={state?.taskList}
        onClick={() => editor.chain().focus().toggleTaskList().run()}
      >
        ☑ List
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.blockquote")}
        pressed={state?.blockquote}
        onClick={() => editor.chain().focus().toggleBlockquote().run()}
      >
        ❝
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.codeBlock")}
        pressed={state?.codeBlock}
        onClick={() => editor.chain().focus().toggleCodeBlock().run()}
      >
        {"{ }"}
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.horizontalRule")}
        onClick={() => editor.chain().focus().setHorizontalRule().run()}
      >
        —
      </ToolbarButton>
      <span aria-hidden="true" className="mx-1 h-5 w-px bg-border" />
      <span
        role="group"
        aria-label={t("editor.alignGroup")}
        className="inline-flex items-center gap-1"
      >
        <ToolbarButton
          label={t("editor.alignLeft")}
          pressed={Boolean(state && !state.alignCenter && !state.alignRight)}
          onClick={() => editor.chain().focus().setTextAlign("left").run()}
        >
          <AlignLeft aria-hidden="true" className="h-4 w-4" />
        </ToolbarButton>
        <ToolbarButton
          label={t("editor.alignCenter")}
          pressed={state?.alignCenter}
          onClick={() => editor.chain().focus().setTextAlign("center").run()}
        >
          <AlignCenter aria-hidden="true" className="h-4 w-4" />
        </ToolbarButton>
        <ToolbarButton
          label={t("editor.alignRight")}
          pressed={state?.alignRight}
          onClick={() => editor.chain().focus().setTextAlign("right").run()}
        >
          <AlignRight aria-hidden="true" className="h-4 w-4" />
        </ToolbarButton>
      </span>
      <span aria-hidden="true" className="mx-1 h-5 w-px bg-border" />
      <ToolbarButton label={t("editor.link")} pressed={state?.link} onClick={setLink}>
        Link
      </ToolbarButton>
      <ToolbarButton label={t("editor.linkToNote")} onClick={onPickNote}>
        {t("editor.linkToNote")}
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.insertAttachment")}
        disabled={uploading}
        onClick={() => fileInputRef.current?.click()}
      >
        {uploading ? t("editor.uploading") : t("editor.insertAttachment")}
      </ToolbarButton>
      <input
        ref={fileInputRef}
        type="file"
        accept={ATTACHMENT_ACCEPT}
        multiple
        className="hidden"
        aria-label={t("editor.chooseFile")}
        onChange={onFileChange}
      />
      <ToolbarButton
        label={t("editor.insertExistingAttachment")}
        onClick={onPickAttachment}
      >
        {t("editor.insertExistingAttachment")}
      </ToolbarButton>
      <span aria-hidden="true" className="mx-1 h-5 w-px bg-border" />
      <ToolbarButton
        label={t("editor.undo")}
        disabled={!state?.canUndo}
        onClick={() => editor.chain().focus().undo().run()}
      >
        ↶
      </ToolbarButton>
      <ToolbarButton
        label={t("editor.redo")}
        disabled={!state?.canRedo}
        onClick={() => editor.chain().focus().redo().run()}
      >
        ↷
      </ToolbarButton>
    </div>
  );
}
