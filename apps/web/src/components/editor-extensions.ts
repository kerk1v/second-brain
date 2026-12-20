import type { Extensions } from "@tiptap/core";
import Placeholder from "@tiptap/extension-placeholder";
import { TaskItem, TaskList } from "@tiptap/extension-list";
import StarterKit from "@tiptap/starter-kit";
import { AttachmentImage } from "@/components/attachment-image";

export interface EditorExtensionOptions {
  tenantId: string;
  collaborative: boolean;
  placeholder?: string;
}

export function buildEditorExtensions({
  tenantId,
  collaborative,
  placeholder,
}: EditorExtensionOptions): Extensions {
  return [
    StarterKit.configure({
      undoRedo: collaborative ? false : undefined,
      heading: { levels: [1, 2, 3, 4] },
      link: {
        openOnClick: false,
        autolink: true,
        HTMLAttributes: { rel: "noopener noreferrer nofollow", target: "_blank" },
      },
    }),
    TaskList,
    TaskItem.configure({ nested: true }),
    AttachmentImage.configure({ inline: true, allowBase64: false, tenantId }),
    Placeholder.configure({ placeholder: placeholder ?? "" }),
  ];
}
