import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import TiptapSurface from "@/components/tiptap-surface";
import { I18nProvider } from "@/lib/i18n";
import { ImageUploadError } from "@/lib/attachments";
import type { EditorDoc } from "@/lib/types";

const initialDoc: EditorDoc = {
  type: "doc",
  content: [
    { type: "paragraph", content: [{ type: "text", text: "Hello editor" }] },
  ],
};

function renderSurface(overrides: Partial<Parameters<typeof TiptapSurface>[0]> = {}) {
  const onChange = vi.fn();
  const uploadAttachment = vi.fn(
    async (file: File): Promise<{ attachmentId: string; filename: string; contentType?: string; sizeBytes?: number }> => ({
      attachmentId: "att-1",
      filename: file.name || "photo.png",
      contentType: file.type || undefined,
      sizeBytes: file.size,
    }),
  );
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const utils = render(
    <QueryClientProvider client={queryClient}>
      <I18nProvider initialLocale="en">
        <TiptapSurface
        tenantId="ws-1"
        documentId="doc-1"
        initialDoc={initialDoc}
        editable
        ariaLabel="Content"
        onChange={onChange}
        uploadAttachment={uploadAttachment}
          {...overrides}
        />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { ...utils, onChange, uploadAttachment };
}

describe("TiptapSurface", () => {
  it("renders the WYSIWYG editor and toolbar and inserts uploaded images inline", async () => {
    const { uploadAttachment, onChange } = renderSurface();
    const editor = await screen.findByRole("textbox", { name: "Content" });
    expect(editor).toHaveTextContent("Hello editor");
    expect(screen.getByRole("toolbar", { name: "Formatting toolbar" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bold" })).toBeInTheDocument();

    const input = screen.getByLabelText("Choose image or file") as HTMLInputElement;
    const file = new File([new Uint8Array([1, 2])], "photo.png", { type: "image/png" });
    const user = userEvent.setup();
    await user.upload(input, file);
    await waitFor(() => expect(uploadAttachment).toHaveBeenCalledWith(file));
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

  it("resizes an image with presets and edits its caption in the editor", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/documents?")) {
        return new Response(JSON.stringify({ items: [], next_cursor: null }), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ detail: "not mocked" }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const { uploadAttachment, onChange } = renderSurface();
    await screen.findByRole("textbox", { name: "Content" });
    const user = userEvent.setup();

    const input = screen.getByLabelText("Choose image or file") as HTMLInputElement;
    const file = new File([new Uint8Array([1, 2])], "photo.png", { type: "image/png" });
    await user.upload(input, file);
    await waitFor(() => expect(uploadAttachment).toHaveBeenCalled());
    const image = await screen.findByRole("img", { name: "photo.png" });
    await user.click(image);

    const medium = await screen.findByRole("button", { name: "Medium (50%)" });
    expect(screen.getByRole("group", { name: "Image size" })).toBeInTheDocument();
    expect(medium).toHaveAttribute("aria-pressed", "false");
    await user.click(medium);
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some((doc) => JSON.stringify(doc).includes('"widthPercent":50')),
      ).toBe(true);
    });
    expect(screen.getByRole("button", { name: "Medium (50%)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    const caption = screen.getByLabelText("Image caption");
    expect(caption).toHaveAttribute("placeholder", "Add a caption");
    await user.type(caption, "Architecture overview");
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some((doc) =>
          JSON.stringify(doc).includes('"caption":"Architecture overview"'),
        ),
      ).toBe(true);
    });

    await user.click(screen.getByRole("button", { name: "Original (100%)" }));
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      const last = docs[docs.length - 1];
      expect(JSON.stringify(last)).toContain('"caption":"Architecture overview"');
    });
  });

  it("drops a non-image file as a file attachment card with icon and filename", async () => {
    const uploadAttachment = vi.fn(async (file: File) => ({
      attachmentId: "att-7",
      filename: file.name,
      contentType: "application/pdf",
      sizeBytes: file.size,
    }));
    const { onChange } = renderSurface({ uploadAttachment });
    const editor = await screen.findByRole("textbox", { name: "Content" });
    const file = new File([new Uint8Array([1, 2, 3])], "report.pdf", {
      type: "application/pdf",
    });
    const surface = editor.closest(".tiptap-surface");
    expect(surface).not.toBeNull();
    fireEvent.drop(surface as Element, {
      dataTransfer: { files: [file], items: [], types: ["Files"] },
    });
    await waitFor(() => expect(uploadAttachment).toHaveBeenCalledWith(file));
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some(
          (doc) =>
            JSON.stringify(doc).includes('"type":"fileAttachment"') &&
            JSON.stringify(doc).includes('"attachmentId":"att-7"') &&
            JSON.stringify(doc).includes('"filename":"report.pdf"'),
        ),
      ).toBe(true);
    });
    const link = await screen.findByRole("link", { name: "Download report.pdf" });
    expect(link).toHaveAttribute(
      "href",
      "/api/backend/v1/workspaces/ws-1/attachments/att-7/download",
    );
    const card = link.closest("[data-file-attachment-card]");
    expect(card).not.toBeNull();
    expect(card?.querySelector("svg")).not.toBeNull();
    expect(screen.getByText("report.pdf")).toBeInTheDocument();
  });

  it("inserts a non-image file picked from the toolbar as a file card", async () => {
    const { uploadAttachment, onChange } = renderSurface();
    await screen.findByRole("textbox", { name: "Content" });
    const user = userEvent.setup();
    const input = screen.getByLabelText("Choose image or file") as HTMLInputElement;
    expect(input.accept).toContain(".py");
    const file = new File(["print(1)"], "main.py", { type: "" });
    await user.upload(input, file);
    await waitFor(() =>
      expect(uploadAttachment).toHaveBeenCalledWith(file),
    );
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some(
          (doc) =>
            JSON.stringify(doc).includes('"type":"fileAttachment"') &&
            JSON.stringify(doc).includes('"filename":"main.py"') &&
            JSON.stringify(doc).includes('"contentType":"text/plain"'),
        ),
      ).toBe(true);
    });
  });

  it("ignores dropped files that are not allowed attachments", async () => {
    const { uploadAttachment, onChange } = renderSurface();
    const editor = await screen.findByRole("textbox", { name: "Content" });
    const surface = editor.closest(".tiptap-surface") as Element;
    fireEvent.drop(surface, {
      dataTransfer: {
        files: [new File(["x"], "bundle.zip", { type: "application/zip" })],
        items: [],
        types: ["Files"],
      },
    });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(uploadAttachment).not.toHaveBeenCalled();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("inserts existing attachments from this note as an image or a file card", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/attachments?document_id=")) {
        return new Response(
          JSON.stringify([
            {
              id: "att-existing-img",
              document_id: "doc-1",
              filename: "photo.png",
              content_type: "image/png",
              size_bytes: 2048,
              status: "ready",
              created_at: "2026-12-22T10:00:00Z",
              download_url: null,
              preview_url: null,
            },
            {
              id: "att-existing-pdf",
              document_id: "doc-1",
              filename: "report.pdf",
              content_type: "application/pdf",
              size_bytes: 4096,
              status: "ready",
              created_at: "2026-12-22T10:00:00Z",
              download_url: null,
              preview_url: null,
            },
            {
              id: "att-pending",
              document_id: "doc-1",
              filename: "pending.pdf",
              content_type: "application/pdf",
              size_bytes: 10,
              status: "pending",
              created_at: "2026-12-22T10:00:00Z",
              download_url: null,
              preview_url: null,
            },
          ]),
          { status: 200, headers: { "content-type": "application/json" } },
        );
      }
      return new Response(JSON.stringify({ detail: "not mocked" }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const { onChange } = renderSurface();
    await screen.findByRole("textbox", { name: "Content" });
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Insert from this note" }));
    const dialog = await screen.findByRole("dialog", { name: "Attachments in this note" });
    expect(dialog).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Insert photo.png" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Insert pending.pdf" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Insert photo.png" }));
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some(
          (doc) =>
            JSON.stringify(doc).includes('"type":"image"') &&
            JSON.stringify(doc).includes('"attachmentId":"att-existing-img"'),
        ),
      ).toBe(true);
    });
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Attachments in this note" })).not.toBeInTheDocument(),
    );

    await user.click(screen.getByRole("button", { name: "Insert from this note" }));
    await screen.findByRole("dialog", { name: "Attachments in this note" });
    await user.click(await screen.findByRole("button", { name: "Insert report.pdf" }));
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some(
          (doc) =>
            JSON.stringify(doc).includes('"type":"fileAttachment"') &&
            JSON.stringify(doc).includes('"attachmentId":"att-existing-pdf"') &&
            JSON.stringify(doc).includes('"filename":"report.pdf"'),
        ),
      ).toBe(true);
    });
    expect(
      screen.getByRole("link", { name: "Download report.pdf" }),
    ).toHaveAttribute(
      "href",
      "/api/backend/v1/workspaces/ws-1/attachments/att-existing-pdf/download",
    );
  });

  it("closes the attachment picker with Escape and shows an empty state", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/attachments?document_id=")) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ detail: "not mocked" }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    renderSurface();
    await screen.findByRole("textbox", { name: "Content" });
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Insert from this note" }));
    expect(
      await screen.findByText("No attachments in this note yet."),
    ).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Attachments in this note" })).not.toBeInTheDocument(),
    );
  });

  it("shows a read-only caption without resize or caption controls", async () => {
    const docWithCaption: EditorDoc = {
      type: "doc",
      content: [
        {
          type: "paragraph",
          content: [
            {
              type: "image",
              attrs: {
                attachmentId: "att-1",
                src: null,
                alt: "photo.png",
                title: "photo.png",
                widthPercent: 50,
                caption: "Existing caption",
              },
            },
          ],
        },
      ],
    };
    renderSurface({ editable: false, initialDoc: docWithCaption });
    const image = await screen.findByRole("img", { name: "photo.png" });
    expect(image).toBeInTheDocument();
    expect(screen.getByText("Existing caption")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Image size" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Image caption")).not.toBeInTheDocument();
  });

  it("aligns text left, center and right from the toolbar and reflects aria-pressed", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/documents?")) {
        return new Response(JSON.stringify({ items: [], next_cursor: null }), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ detail: "not mocked" }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const { onChange } = renderSurface();
    await screen.findByRole("textbox", { name: "Content" });
    const user = userEvent.setup();

    const group = screen.getByRole("group", { name: "Text alignment" });
    expect(group).toBeInTheDocument();
    const left = screen.getByRole("button", { name: "Align left" });
    const center = screen.getByRole("button", { name: "Align center" });
    const right = screen.getByRole("button", { name: "Align right" });
    expect(left).toHaveAttribute("aria-pressed", "true");
    expect(center).toHaveAttribute("aria-pressed", "false");
    expect(right).toHaveAttribute("aria-pressed", "false");

    await user.click(center);
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(docs.some((doc) => JSON.stringify(doc).includes('"textAlign":"center"'))).toBe(true);
    });
    await waitFor(() => expect(center).toHaveAttribute("aria-pressed", "true"));
    expect(left).toHaveAttribute("aria-pressed", "false");

    await user.click(right);
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(docs.some((doc) => JSON.stringify(doc).includes('"textAlign":"right"'))).toBe(true);
    });
    await waitFor(() => expect(right).toHaveAttribute("aria-pressed", "true"));

    await user.click(left);
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(docs.some((doc) => JSON.stringify(doc).includes('"textAlign":"left"'))).toBe(true);
    });
    await waitFor(() => expect(left).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByRole("textbox", { name: "Content" })).toBeInTheDocument();
  });

  it("hides the toolbar and makes the editor read-only when not editable", async () => {
    const { onChange } = renderSurface({ editable: false });
    const editor = await screen.findByRole("textbox", { name: "Content" });
    expect(editor).toHaveAttribute("contenteditable", "false");
    expect(screen.queryByRole("toolbar")).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Text alignment" })).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("inserts a note link from the picker and includes it in the document", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/documents?")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "doc-1",
                title: "Current note",
                version: 1,
                created_at: "2026-12-20T10:00:00Z",
                updated_at: "2026-12-20T10:00:00Z",
                space_id: null,
                inbox: true,
              },
              {
                id: "doc-2",
                title: "Target Note",
                version: 1,
                created_at: "2026-12-20T10:00:00Z",
                updated_at: "2026-12-20T10:00:00Z",
                space_id: null,
                inbox: true,
              },
            ],
            next_cursor: null,
          }),
          { status: 200, headers: { "content-type": "application/json" } },
        );
      }
      return new Response(JSON.stringify({ detail: "not mocked" }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const { onChange } = renderSurface();
    await screen.findByRole("textbox", { name: "Content" });
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Link to note" }));
    const dialog = await screen.findByRole("dialog", { name: "Link to a note" });
    expect(dialog).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Target Note" })).toBeInTheDocument();
    // The current note is excluded from the picker.
    expect(screen.queryByRole("button", { name: "Current note" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Target Note" }));
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some(
          (doc) =>
            JSON.stringify(doc).includes('"type":"wikiLink"') &&
            JSON.stringify(doc).includes('"documentId":"doc-2"') &&
            JSON.stringify(doc).includes('"title":"Target Note"'),
        ),
      ).toBe(true);
    });
    const link = screen
      .getByRole("textbox", { name: "Content" })
      .querySelector("a.wiki-link");
    expect(link).not.toBeNull();
    expect(link?.getAttribute("href")).toBe("/app/ws-1/doc/doc-2");
    expect(link?.textContent).toBe("Target Note");
    expect(screen.queryByRole("dialog", { name: "Link to a note" })).not.toBeInTheDocument();
  });

  it("shows notes from all spaces with labels and filters the picker by space", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/spaces")) {
        return new Response(
          JSON.stringify([
            { id: "space-work", name: "Work", position: 0, created_at: "2026-12-21T10:00:00Z" },
            { id: "space-home", name: "Home", position: 1, created_at: "2026-12-21T10:00:00Z" },
          ]),
          { status: 200, headers: { "content-type": "application/json" } },
        );
      }
      if (url.includes("/documents?")) {
        const requested = new URL(url, "http://test");
        const spaceFilter = requested.searchParams.get("space_id");
        const items = [
          {
            id: "doc-2",
            title: "Shared Title",
            version: 1,
            created_at: "2026-12-21T10:00:00Z",
            updated_at: "2026-12-21T10:00:00Z",
            space_id: "space-work",
            inbox: false,
          },
          {
            id: "doc-3",
            title: "Shared Title",
            version: 1,
            created_at: "2026-12-21T10:00:00Z",
            updated_at: "2026-12-21T10:00:00Z",
            space_id: "space-home",
            inbox: false,
          },
          {
            id: "doc-4",
            title: "Inbox Note",
            version: 1,
            created_at: "2026-12-21T10:00:00Z",
            updated_at: "2026-12-21T10:00:00Z",
            space_id: null,
            inbox: true,
          },
        ].filter((item) => !spaceFilter || item.space_id === spaceFilter);
        return new Response(
          JSON.stringify({ items, next_cursor: null }),
          { status: 200, headers: { "content-type": "application/json" } },
        );
      }
      return new Response(JSON.stringify({ detail: "not mocked" }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const { onChange } = renderSurface();
    await screen.findByRole("textbox", { name: "Content" });
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Link to note" }));
    const dialog = await screen.findByRole("dialog", { name: "Link to a note" });
    const listbox = within(dialog).getByRole("listbox", { name: "Link to a note" });

    expect(await within(listbox).findAllByRole("button", { name: "Shared Title" })).toHaveLength(2);
    expect(within(listbox).getByText("Work")).toBeInTheDocument();
    expect(within(listbox).getByText("Home")).toBeInTheDocument();
    expect(within(listbox).getByText("Inbox")).toBeInTheDocument();

    const initialDocumentCall = fetchMock.mock.calls.find((call) =>
      String(call[0]).includes("/documents?"),
    );
    expect(new URL(String(initialDocumentCall?.[0]), "http://test").searchParams.has("space_id")).toBe(false);

    const spaceSelect = screen.getByLabelText("Filter by space");
    expect(spaceSelect).toHaveValue("");
    expect(within(spaceSelect).getByRole("option", { name: "All spaces" })).toBeInTheDocument();
    await user.selectOptions(spaceSelect, "space-home");
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some((call) => {
          const url = String(call[0]);
          return url.includes("/documents?") && url.includes("space_id=space-home");
        }),
      ).toBe(true);
    });
    await waitFor(() => {
      expect(within(listbox).getAllByRole("button", { name: "Shared Title" })).toHaveLength(1);
    });
    expect(within(listbox).queryByText("Inbox")).not.toBeInTheDocument();

    await user.click(within(listbox).getByRole("button", { name: "Shared Title" }));
    await waitFor(() => {
      const docs = onChange.mock.calls.map((call) => call[0] as EditorDoc);
      expect(
        docs.some(
          (doc) =>
            JSON.stringify(doc).includes('"documentId":"doc-3"') &&
            JSON.stringify(doc).includes('"title":"Shared Title"'),
        ),
      ).toBe(true);
    });
  });

  it("searches notes through the title filter in the picker", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      return new Response(
        JSON.stringify({ items: [], next_cursor: null, url }),
        { status: 200, headers: { "content-type": "application/json" } },
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    renderSurface();
    await screen.findByRole("textbox", { name: "Content" });
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Link to note" }));
    const search = await screen.findByLabelText("Search notes");
    await user.type(search, "quarter");
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some((call) => String(call[0]).includes("q=quarter")),
      ).toBe(true);
    });
    expect(await screen.findByText("No notes found.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog", { name: "Link to a note" })).not.toBeInTheDocument();
  });

  it("tells the uploader when an attachment is deleted as malware", async () => {
    const uploadAttachment = vi.fn(async () => {
      throw new ImageUploadError("malware-detected", "deleted");
    });
    renderSurface({ uploadAttachment });
    await screen.findByRole("textbox", { name: "Content" });
    const input = screen.getByLabelText("Choose image or file") as HTMLInputElement;
    const user = userEvent.setup();
    await user.upload(input, new File(["%PDF"], "infected.pdf", { type: "application/pdf" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This file contains malware and was deleted.",
    );
  });
});
