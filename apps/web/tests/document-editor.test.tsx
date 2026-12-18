import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DocumentEditor } from "@/components/document-editor";
import type { DocumentDetail, Workspace } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn(), refresh: vi.fn() }),
}));

const workspace: Workspace = {
  id: "ws-1",
  slug: "personal",
  name: "Personal",
  role: "owner",
};

const document: DocumentDetail = {
  id: "doc-1",
  title: "First note",
  version: 1,
  content: {
    schema_version: 1,
    blocks: [
      {
        type: "paragraph",
        content: [{ type: "text", text: "Hello" }],
      },
    ],
  },
  plaintext: "Hello",
  created_by: "user-1",
  updated_by: "user-1",
  created_at: "2026-12-18T10:00:00Z",
  updated_at: "2026-12-18T10:00:00Z",
};

function renderWithQuery(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>{ui}</QueryClientProvider>,
  );
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderEditor() {
  return renderWithQuery(
    <DocumentEditor userId="user-1" workspace={workspace} documentId="doc-1" />,
  );
}

afterEach(() => {
  push.mockReset();
  vi.restoreAllMocks();
});

describe("DocumentEditor", () => {
  it("loads a document and saves title and plaintext as BlockNote content", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(document))
      .mockResolvedValueOnce(
        jsonResponse({
          ...document,
          title: "Renamed",
          plaintext: "Hello\nMore",
          version: 2,
          content: { schema_version: 1, blocks: [] },
        }),
      )
      .mockResolvedValue(jsonResponse({ items: [], next_cursor: null }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    const title = await screen.findByLabelText("Title");
    expect(title).toHaveValue("First note");
    expect(screen.getByLabelText("Content")).toHaveValue("Hello");

    await user.clear(title);
    await user.type(title, "Renamed");
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Content"), "\nMore");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Saved")).toBeInTheDocument();
    const patch = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "PATCH",
    );
    expect(patch?.[0]).toBe("/api/backend/v1/workspaces/ws-1/documents/doc-1");
    const body = JSON.parse((patch?.[1] as RequestInit).body as string);
    expect(body.expected_version).toBe(1);
    expect(body.title).toBe("Renamed");
    expect(body.content.schema_version).toBe(1);
    expect(body.content.blocks).toHaveLength(2);
    expect(body.content.blocks[1].content[0].text).toBe("More");
  });

  it("offers reload on version conflict without losing the draft", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(document))
      .mockResolvedValueOnce(
        jsonResponse(
          {
            type: "urn:secondbrain:problem:version-conflict",
            title: "Version conflict",
            status: 409,
            detail: "The document changed since you loaded it",
            current_version: 3,
          },
          409,
        ),
      )
      .mockResolvedValueOnce(
        jsonResponse({ ...document, version: 3, plaintext: "Remote text" }),
      );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    const body = await screen.findByLabelText("Content");
    await user.type(body, " local");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "changed somewhere else",
    );
    expect(body).toHaveValue("Hello local");
    await user.click(screen.getByRole("button", { name: "Reload latest" }));
    await waitFor(() =>
      expect(screen.getByLabelText("Content")).toHaveValue("Remote text"),
    );
  });

  it("keeps the draft and offers retry when saving fails", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(document))
      .mockResolvedValueOnce(
        jsonResponse(
          {
            type: "urn:secondbrain:problem:internal-error",
            title: "Internal server error",
            status: 500,
            detail: "An unexpected error occurred",
          },
          500,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    const title = await screen.findByLabelText("Title");
    await user.type(title, "!");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An unexpected error occurred",
    );
    expect(screen.getByText("Save failed")).toBeInTheDocument();
    expect(title).toHaveValue("First note!");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("deletes after confirmation and returns to the workspace", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(document))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValue(jsonResponse({ items: [], next_cursor: null }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    await screen.findByLabelText("Title");
    await user.click(screen.getByRole("button", { name: "Delete note" }));
    expect(screen.getByText("Delete this note?")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app/ws-1"));
    const del = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "DELETE",
    );
    expect(del?.[0]).toBe("/api/backend/v1/workspaces/ws-1/documents/doc-1");
  });

  it("renders read-only for viewers", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(document)));
    renderWithQuery(
      <DocumentEditor
        userId="user-1"
        workspace={{ ...workspace, role: "viewer" }}
        documentId="doc-1"
      />,
    );
    const title = await screen.findByLabelText("Title");
    expect(title).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete note" })).not.toBeInTheDocument();
  });
});
