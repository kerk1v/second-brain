import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DocumentEditor } from "@/components/document-editor";
import type { DocumentDetail, Workspace } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn(), refresh: vi.fn() }),
}));

vi.mock("@/components/blocknote-surface", () => ({
  default: function MockBlockNote({
    initialBlocks,
    onChange,
    editable,
    ariaLabel,
  }: {
    initialBlocks: Array<Record<string, unknown>>;
    onChange: (blocks: Array<Record<string, unknown>>) => void;
    editable: boolean;
    ariaLabel: string;
  }) {
    const text = initialBlocks
      .map((block) => {
        const content = block.content as
          | Array<{ text?: string }>
          | undefined;
        return Array.isArray(content)
          ? content.map((item) => item.text ?? "").join("")
          : "";
      })
      .join("\n");
    return (
      <textarea
        aria-label={ariaLabel}
        readOnly={!editable}
        value={text}
        onChange={(event) =>
          onChange(
            event.target.value.split("\n").map((line) => ({
              type: "paragraph",
              content: line ? [{ type: "text", text: line }] : [],
            })),
          )
        }
      />
    );
  },
}));

const workspace: Workspace = {
  id: "ws-1",
  slug: "personal",
  name: "Personal",
  role: "owner",
};

const baseDocument: DocumentDetail = {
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
  content_hash: "hash",
  tags: [],
  space_id: null,
  inbox: true,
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

type Handler = (method: string, url: string, init?: RequestInit) => Response | undefined;

function makeFetch(handler: Handler) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    const custom = handler(method, url, init);
    if (custom) return custom;
    if (url.includes("/spaces")) return jsonResponse([]);
    if (url.includes("/now")) return jsonResponse({ pinned: [], recent: [] });
    if (url.includes("/attachments")) return jsonResponse([]);
    if (url.includes("/versions")) return jsonResponse({ items: [] });
    if (url.includes("/backlinks")) return jsonResponse({ items: [] });
    if (url.includes("/documents?") || url.endsWith("/documents")) {
      return jsonResponse({ items: [], next_cursor: null });
    }
    if (url.endsWith("/documents/doc-1") && method === "GET") {
      return jsonResponse(baseDocument);
    }
    return jsonResponse({ detail: "not mocked" }, 404);
  });
}

function renderEditor(workspaceOverride: Workspace = workspace) {
  return renderWithQuery(
    <DocumentEditor
      userId="user-1"
      workspace={workspaceOverride}
      documentId="doc-1"
    />,
  );
}

afterEach(() => {
  push.mockReset();
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("DocumentEditor", () => {
  it("loads a document and saves title, blocks, tags and space with BlockNote content", async () => {
    const fetchMock = makeFetch((method, url, init) => {
      if (url.endsWith("/documents/doc-1") && method === "PATCH") {
        const body = JSON.parse((init?.body as string) ?? "{}");
        return jsonResponse({
          ...baseDocument,
          title: body.title,
          content: body.content,
          version: 2,
          tags: (body.tag_names as string[]).map((name: string, i: number) => ({
            id: `t-${i}`,
            name,
          })),
        });
      }
      return undefined;
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    const title = await screen.findByLabelText("Title");
    expect(title).toHaveValue("First note");
    const content = await screen.findByLabelText("Content");
    expect(content).toHaveValue("Hello");

    await user.clear(title);
    await user.type(title, "Renamed");
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();

    const bodyField = screen.getByLabelText("Content");
    fireEvent.change(bodyField, { target: { value: "Hello\nMore" } });
    await user.type(screen.getByLabelText("Tags"), " idea , urgent ");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Saved")).toBeInTheDocument();
    const patch = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "PATCH",
    );
    expect(patch?.[0]).toBe("/api/backend/v1/workspaces/ws-1/documents/doc-1");
    const body = JSON.parse((patch?.[1] as RequestInit).body as string);
    expect(body.expected_version).toBe(1);
    expect(body.title).toBe("Renamed");
    expect(body.save_source).toBe("manual");
    expect(body.content.schema_version).toBe(1);
    expect(body.content.blocks).toHaveLength(2);
    expect(body.tag_names).toEqual(["idea", "urgent"]);
    expect(body.space_id).toBeNull();
  });

  it("flushes pending changes on blur without clicking Save", async () => {
    const fetchMock = makeFetch((method, url, init) => {
      if (url.endsWith("/documents/doc-1") && method === "PATCH") {
        const body = JSON.parse((init?.body as string) ?? "{}");
        return jsonResponse({ ...baseDocument, title: body.title, version: 2 });
      }
      return undefined;
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();
    const title = await screen.findByLabelText("Title");
    await user.type(title, "!");
    fireEvent.blur(title, { relatedTarget: null });
    await waitFor(() => {
      const patch = fetchMock.mock.calls.find(
        (call) => (call[1] as RequestInit | undefined)?.method === "PATCH",
      );
      expect(patch).toBeTruthy();
      const body = JSON.parse((patch?.[1] as RequestInit).body as string);
      expect(body.title).toBe("First note!");
      expect(body.save_source).toBe("autosave");
    });
  });

  it("offers reload on version conflict without losing the draft", async () => {
    let getCount = 0;
    const fetchMock = makeFetch((method, url) => {
      if (url.endsWith("/documents/doc-1") && method === "GET") {
        getCount += 1;
        if (getCount === 1) return jsonResponse(baseDocument);
        return jsonResponse({
          ...baseDocument,
          version: 3,
          title: "Remote title",
          content: {
            schema_version: 1,
            blocks: [
              { type: "paragraph", content: [{ type: "text", text: "Remote text" }] },
            ],
          },
        });
      }
      if (url.endsWith("/documents/doc-1") && method === "PATCH") {
        return jsonResponse(
          {
            type: "urn:secondbrain:problem:version-conflict",
            title: "Version conflict",
            status: 409,
            detail: "The document changed since you loaded it",
            current_version: 3,
          },
          409,
        );
      }
      return undefined;
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    const body = await screen.findByLabelText("Content");
    fireEvent.change(body, { target: { value: "Hello local draft" } });
    await waitFor(() => expect(screen.getByLabelText("Content")).toHaveValue("Hello local draft"));
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "changed somewhere else",
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Content")).toHaveValue("Hello local draft"),
    );
    await user.click(screen.getByRole("button", { name: "Reload latest" }));
    await waitFor(() =>
      expect(screen.getByLabelText("Content")).toHaveValue("Remote text"),
    );
    expect(screen.getByLabelText("Title")).toHaveValue("Remote title");
  });

  it("keeps the draft and offers retry when saving fails", async () => {
    const fetchMock = makeFetch((method, url) => {
      if (url.endsWith("/documents/doc-1") && method === "PATCH") {
        return jsonResponse(
          {
            type: "urn:secondbrain:problem:internal-error",
            title: "Internal server error",
            status: 500,
            detail: "An unexpected error occurred",
          },
          500,
        );
      }
      return undefined;
    });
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
    const fetchMock = makeFetch((method, url) => {
      if (url.endsWith("/documents/doc-1") && method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return undefined;
    });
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
    const fetchMock = makeFetch(() => undefined);
    vi.stubGlobal("fetch", fetchMock);
    renderEditor({ ...workspace, role: "viewer" });
    const title = await screen.findByLabelText("Title");
    expect(title).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete note" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Pin to Now" })).not.toBeInTheDocument();
  });
});
