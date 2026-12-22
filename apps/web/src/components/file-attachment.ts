import { mergeAttributes, Node } from "@tiptap/core";
import { ReactNodeViewRenderer } from "@tiptap/react";
import { FileAttachmentNodeView } from "@/components/file-attachment-node-view";

export interface FileAttachmentOptions {
  tenantId: string | null;
}

function parseSize(value: string | null): number {
  const parsed = Number.parseInt(value ?? "", 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
}

/**
 * Inline non-image attachment card (ADR 0050). Attrs carry the attachment id,
 * original filename, canonical content type and size; the download URL is
 * derived from the authenticated download proxy at render time.
 */
export const FileAttachment = Node.create<FileAttachmentOptions>({
  name: "fileAttachment",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,

  addOptions() {
    return { tenantId: null };
  },

  addAttributes() {
    return {
      attachmentId: {
        default: null,
        parseHTML: (element: HTMLElement) => element.getAttribute("data-attachment-id"),
        renderHTML: (attributes: Record<string, unknown>) =>
          attributes.attachmentId
            ? { "data-attachment-id": String(attributes.attachmentId) }
            : {},
      },
      filename: {
        default: "",
        parseHTML: (element: HTMLElement) => element.getAttribute("data-filename") ?? "",
        renderHTML: (attributes: Record<string, unknown>) => ({
          "data-filename": String(attributes.filename ?? ""),
        }),
      },
      contentType: {
        default: "",
        parseHTML: (element: HTMLElement) =>
          element.getAttribute("data-content-type") ?? "",
        renderHTML: (attributes: Record<string, unknown>) => ({
          "data-content-type": String(attributes.contentType ?? ""),
        }),
      },
      sizeBytes: {
        default: 0,
        parseHTML: (element: HTMLElement) =>
          parseSize(element.getAttribute("data-size-bytes")),
        renderHTML: (attributes: Record<string, unknown>) => ({
          "data-size-bytes": String(attributes.sizeBytes ?? 0),
        }),
      },
    };
  },

  parseHTML() {
    return [{ tag: "span[data-file-attachment]" }];
  },

  renderHTML({ HTMLAttributes, node }) {
    const filename = String(node.attrs.filename || "file");
    return [
      "span",
      mergeAttributes(HTMLAttributes, { "data-file-attachment": "" }),
      filename,
    ];
  },

  addNodeView() {
    return ReactNodeViewRenderer(FileAttachmentNodeView);
  },
});
