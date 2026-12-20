import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import TiptapSurface from "@/components/tiptap-surface";
import { I18nProvider } from "@/lib/i18n";
import type { EditorDoc } from "@/lib/types";

const initialDoc: EditorDoc = {
  type: "doc",
  content: [
    { type: "paragraph", content: [{ type: "text", text: "Hello editor" }] },
  ],
};

function renderSurface(overrides: Partial<Parameters<typeof TiptapSurface>[0]> = {}) {
  const onChange = vi.fn();
  const uploadImage = vi.fn().mockResolvedValue({
    attachmentId: "att-1",
    filename: "photo.png",
  });
  const utils = render(
    <I18nProvider initialLocale="en">
      <TiptapSurface
        tenantId="ws-1"
        initialDoc={initialDoc}
        editable
        ariaLabel="Content"
        onChange={onChange}
        uploadImage={uploadImage}
        {...overrides}
      />
    </I18nProvider>,
  );
  return { ...utils, onChange, uploadImage };
}

describe("TiptapSurface", () => {
  it("renders the WYSIWYG editor and toolbar and inserts uploaded images inline", async () => {
    const { uploadImage, onChange } = renderSurface();
    const editor = await screen.findByRole("textbox", { name: "Content" });
    expect(editor).toHaveTextContent("Hello editor");
    expect(screen.getByRole("toolbar", { name: "Formatting toolbar" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bold" })).toBeInTheDocument();

    const input = screen.getByLabelText("Choose image file") as HTMLInputElement;
    const file = new File([new Uint8Array([1, 2])], "photo.png", { type: "image/png" });
    const user = userEvent.setup();
    await user.upload(input, file);
    await waitFor(() => expect(uploadImage).toHaveBeenCalledWith(file));
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some((doc) =>
          JSON.stringify(doc).includes('"attachmentId":"att-1"'),
        ),
      ).toBe(true);
    });
    await waitFor(() => {
      const inserted = screen
        .getByRole("textbox", { name: "Content" })
        .querySelector("img[data-attachment-id]");
      expect(inserted).not.toBeNull();
      expect(inserted?.getAttribute("src")).toBe(
        "/api/backend/v1/workspaces/ws-1/attachments/att-1/content",
      );
      expect(inserted?.getAttribute("data-attachment-id")).toBe("att-1");
    });
  });

  it("hides the toolbar and makes the editor read-only when not editable", async () => {
    const { onChange } = renderSurface({ editable: false });
    const editor = await screen.findByRole("textbox", { name: "Content" });
    expect(editor).toHaveAttribute("contenteditable", "false");
    expect(screen.queryByRole("toolbar")).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });
});
