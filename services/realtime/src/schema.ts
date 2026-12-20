import { getSchema, type Extensions } from "@tiptap/core";
import Image from "@tiptap/extension-image";
import { TaskItem, TaskList } from "@tiptap/extension-list";
import StarterKit from "@tiptap/starter-kit";
import type { Schema } from "@tiptap/pm/model";

/** Inline attachment image node; mirrors apps/web attachment-image extension. */
export const ServerAttachmentImage = Image.extend({
  name: "image",
  addAttributes() {
    return {
      ...this.parent?.(),
      attachmentId: { default: null },
    };
  },
});

export const editorExtensions: Extensions = [
  StarterKit,
  TaskList,
  TaskItem.configure({ nested: true }),
  ServerAttachmentImage.configure({ inline: true, allowBase64: false }),
];

let cachedSchema: Schema | null = null;

export function editorSchema(): Schema {
  if (!cachedSchema) {
    cachedSchema = getSchema(editorExtensions);
  }
  return cachedSchema;
}
