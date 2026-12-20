import Image, { type ImageOptions } from "@tiptap/extension-image";
import { attachmentContentUrl } from "@/lib/attachments";

export interface AttachmentImageOptions extends ImageOptions {
  tenantId: string | null;
}

/**
 * Inline image node backed by an attachment id. The rendered src is derived
 * from the authenticated content proxy; content never stores presigned URLs.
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
});
