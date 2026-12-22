import type { Extensions } from "@tiptap/core";
import Highlight from "@tiptap/extension-highlight";
import Placeholder from "@tiptap/extension-placeholder";
import TextAlign from "@tiptap/extension-text-align";
import { TaskItem, TaskList } from "@tiptap/extension-list";
import StarterKit from "@tiptap/starter-kit";
import { AttachmentImage } from "@/components/attachment-image";
import { FileAttachment } from "@/components/file-attachment";
import { WikiLink } from "@/components/wiki-link";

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
    Highlight,
    TaskList,
    TaskItem.configure({ nested: true }),
    AttachmentImage.configure({ inline: true, allowBase64: false, tenantId }),
    WikiLink.configure({ workspaceId: tenantId }),
    FileAttachment.configure({ tenantId }),
    TextAlign.configure({
      types: ["heading", "paragraph", "blockquote"],
      alignments: ["left", "center", "right"],
    }),
    Placeholder.configure({ placeholder: placeholder ?? "" }),
  ];
}
