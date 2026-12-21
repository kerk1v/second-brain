import Image, { type ImageOptions } from "@tiptap/extension-image";
import { ReactNodeViewRenderer } from "@tiptap/react";
import { AttachmentImageNodeView } from "@/components/attachment-image-node-view";
import { attachmentContentUrl } from "@/lib/attachments";

export interface AttachmentImageOptions extends ImageOptions {
  tenantId: string | null;
}

function parseWidthPercent(element: HTMLElement): number | null {
  const raw = element.getAttribute("data-width-percent");
  if (!raw) return null;
  const value = Number.parseInt(raw, 10);
  if (!Number.isFinite(value)) return null;
  return Math.min(100, Math.max(10, value));
}

/**
 * Inline image node backed by an attachment id. The rendered src is derived
 * from the authenticated content proxy; content never stores presigned URLs.
 *
 * `widthPercent` (10-100, null = natural size) and `caption` implement
 * Confluence-style resizable images with captions (ADR 0044).
 */
export const AttachmentImage = Image.extend<AttachmentImageOptions>({
  name: "image",
  addOptions() {
    return {
      ...(this.parent?.() ?? {
        inline: false,
        allowBase64: false,
        HTMLAttributes: {},
        resize: false as const,
      }),
      tenantId: null,
    };
  },
  addAttributes() {
    const parent = (this.parent?.() ?? {}) as Record<
      string,
      { default?: unknown } | undefined
    >;
    return {
      ...parent,
      attachmentId: {
        default: null,
        parseHTML: (element: HTMLElement) =>
          element.getAttribute("data-attachment-id"),
        renderHTML: (attributes: Record<string, unknown>) =>
          attributes.attachmentId
            ? { "data-attachment-id": String(attributes.attachmentId) }
            : {},
      },
      widthPercent: {
        default: null,
        parseHTML: (element: HTMLElement) => parseWidthPercent(element),
        renderHTML: (attributes: Record<string, unknown>) =>
          typeof attributes.widthPercent === "number"
            ? { "data-width-percent": String(attributes.widthPercent) }
            : {},
      },
      caption: {
        default: "",
        parseHTML: (element: HTMLElement) =>
          element.getAttribute("data-caption") ?? "",
        renderHTML: (attributes: Record<string, unknown>) => {
          const caption = typeof attributes.caption === "string" ? attributes.caption : "";
          return caption.trim() ? { "data-caption": caption } : {};
        },
      },
      src: {
        default: parent.src?.default ?? null,
        parseHTML: (element: HTMLElement) => element.getAttribute("src"),
        renderHTML: (attributes: Record<string, unknown>) => {
          if (attributes.attachmentId && this.options.tenantId) {
            return {
              src: attachmentContentUrl(
                this.options.tenantId,
                String(attributes.attachmentId),
              ),
            };
          }
          return attributes.src ? { src: String(attributes.src) } : {};
        },
      },
    };
  },
  addNodeView() {
    return ReactNodeViewRenderer(AttachmentImageNodeView);
  },
});
