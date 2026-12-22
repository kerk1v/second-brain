import { getSchema, Node, type Extensions } from "@tiptap/core";
import Highlight from "@tiptap/extension-highlight";
import Image from "@tiptap/extension-image";
import { TaskItem, TaskList } from "@tiptap/extension-list";
import TextAlign from "@tiptap/extension-text-align";
import StarterKit from "@tiptap/starter-kit";
import type { Schema } from "@tiptap/pm/model";

/** Inline attachment image node; mirrors apps/web attachment-image extension. */
export const ServerAttachmentImage = Image.extend({
  name: "image",
  addAttributes() {
    return {
      ...this.parent?.(),
      attachmentId: { default: null },
      widthPercent: { default: null },
      caption: { default: "" },
    };
  },
});

/** Inline wiki link node; mirrors apps/web wiki-link extension. */
export const ServerWikiLink = Node.create({
  name: "wikiLink",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,
  addAttributes() {
    return {
      documentId: { default: null },
      title: { default: "" },
    };
  },
});

/** Inline non-image attachment card; mirrors apps/web file-attachment extension. */
export const ServerFileAttachment = Node.create({
  name: "fileAttachment",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,
  addAttributes() {
    return {
      attachmentId: { default: null },
      filename: { default: "" },
      contentType: { default: "" },
      sizeBytes: { default: 0 },
    };
  },
});

export const editorExtensions: Extensions = [
  StarterKit,
  TaskList,
  TaskItem.configure({ nested: true }),
  ServerAttachmentImage.configure({ inline: true, allowBase64: false }),
  ServerWikiLink,
  ServerFileAttachment,
  Highlight,
  TextAlign.configure({
    types: ["heading", "paragraph", "blockquote"],
    alignments: ["left", "center", "right"],
  }),
];

let cachedSchema: Schema | null = null;

export function editorSchema(): Schema {
  if (!cachedSchema) {
    cachedSchema = getSchema(editorExtensions);
  }
  return cachedSchema;
}
