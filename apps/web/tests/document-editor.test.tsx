import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DocumentEditor } from "@/components/document-editor";
import type { DocumentDetail, Workspace } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn(), refresh: vi.fn() }),
}));

vi.mock("@/components/collaborative-surface", () => ({
  default: function MockCollaborativeSurface({
    onChange,
    onReady,
    onStatus,
    editable,
    ariaLabel,
  }: {
    onChange: (doc: { type: "doc"; content: Array<Record<string, unknown>> }) => void;
    onReady?: (
      handle: { snapshot: () => Promise<{ status: string; version?: number }> } | null,
    ) => void;
    onStatus: (status: string) => void;
    editable: boolean;
    ariaLabel: string;
  }) {
    const [text, setText] = useState("Hello");
    const readyRef = useRef(onReady);
    readyRef.current = onReady;
    const statusRef = useRef(onStatus);
    statusRef.current = onStatus;
    useEffect(() => {
      statusRef.current("synced");
      readyRef.current?.({
        snapshot: () => Promise.resolve({ status: "updated", version: 4 }),
      });
      return () => readyRef.current?.(null);
    }, []);
    return (
      <textarea
        aria-label={`collab-${ariaLabel}`}
        readOnly={!editable}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          onChange({
            type: "doc",
            content: [
              {
                type: "paragraph",
                content: [{ type: "text", text: event.target.value }],
              },
            ],
          });
        }}
      />
    );
  },
}));

vi.mock("@/components/tiptap-surface", () => ({
  default: function MockTiptap({
    initialDoc,
    onChange,
    editable,
    ariaLabel,
  }: {
    initialDoc: { type: "doc"; content?: Array<Record<string, unknown>> };
    onChange: (doc: { type: "doc"; content: Array<Record<string, unknown>> }) => void;
    editable: boolean;
    ariaLabel: string;
  }) {
    const text = (initialDoc?.content ?? [])
      .map((node) => {
        const content = node.content as Array<{ text?: string }> | undefined;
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
          onChange({
            type: "doc",
            content: event.target.value.split("\n").map((line) =>
              line
                ? { type: "paragraph", content: [{ type: "text", text: line }] }
                : { type: "paragraph" },
            ),
          })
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
    schema_version: 2,
    doc: {
      type: "doc",
      content: [
        {
          type: "paragraph",
          content: [{ type: "text", text: "Hello" }],
        },
      ],
    },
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
    if (url.includes("/share-links")) return jsonResponse({ items: [] });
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
  it("loads a document and saves title, doc, tags and space with v2 content", async () => {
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
    expect(body.content.schema_version).toBe(2);
    expect(body.content.doc.type).toBe("doc");
    expect(body.content.doc.content).toHaveLength(2);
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
            schema_version: 2,
            doc: {
              type: "doc",
              content: [
                { type: "paragraph", content: [{ type: "text", text: "Remote text" }] },
              ],
            },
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

  it("deletes after confirmation and opens Trash", async () => {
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
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app/ws-1/trash"));
    const del = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "DELETE",
    );
    expect(del?.[0]).toBe("/api/backend/v1/workspaces/ws-1/documents/doc-1");
  });

  it("suggests tags and saves an accepted suggestion without removing manual tags", async () => {
    const fetchMock = makeFetch((method, url, init) => {
      if (url.endsWith("/documents/doc-1/tag-suggestions") && method === "GET") {
        return jsonResponse({
          items: [
            { id: "tag-1", name: "project", score: 0.91, source: "centroid" },
          ],
          degraded: false,
          degraded_reason: null,
          model: "intfloat/multilingual-e5-small",
        });
      }
      if (url.endsWith("/documents/doc-1") && method === "PATCH") {
        const body = JSON.parse((init?.body as string) ?? "{}");
        return jsonResponse({
          ...baseDocument,
          title: body.title,
          version: 2,
          tags: (body.tag_names as string[]).map((name: string, index: number) => ({
            id: `t-${index}`,
            name,
          })),
        });
      }
      return undefined;
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    const tags = await screen.findByLabelText("Tags");
    await user.type(tags, "manual");
    await user.click(await screen.findByRole("button", { name: "Suggest tags" }));
    await user.click(await screen.findByRole("button", { name: "Add tag project" }));
    expect(tags).toHaveValue("manual, project");
    expect(
      screen.queryByRole("button", { name: "Add tag project" }),
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const patch = fetchMock.mock.calls.find(
        (call) => (call[1] as RequestInit | undefined)?.method === "PATCH",
      );
      expect(patch).toBeTruthy();
      const body = JSON.parse((patch?.[1] as RequestInit).body as string);
      expect(body.tag_names).toEqual(["manual", "project"]);
    });
  });

  it("saves tag suggestions when Save is clicked in collaborative mode", async () => {
    const fetchMock = makeFetch((method, url, init) => {
      if (url.endsWith("/realtime-token") && method === "POST") {
        return jsonResponse({
          token: "rt-token",
          room: "tenant:ws-1:doc:doc-1",
          url: "wss://realtime.test/realtime",
          expires_in: 900,
          readonly: false,
          user: { id: "user-1", name: "Rita", color: "#1d4ed8" },
        });
      }
      if (url.endsWith("/documents/doc-1/tag-suggestions") && method === "GET") {
        return jsonResponse({
          items: [{ id: "tag-1", name: "project", score: 0.9, source: "centroid" }],
          degraded: false,
          degraded_reason: null,
          model: "intfloat/multilingual-e5-small",
        });
      }
      if (url.endsWith("/documents/doc-1") && method === "PATCH") {
        const body = JSON.parse((init?.body as string) ?? "{}");
        return jsonResponse({
          ...baseDocument,
          title: body.title,
          version: (body.expected_version ?? 1) + 1,
          tags: (body.tag_names as string[]).map((name: string, index: number) => ({
            id: `t-${index}`,
            name,
          })),
        });
      }
      return undefined;
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    expect(await screen.findByLabelText("collab-Content")).toHaveValue("Hello");
    await user.click(screen.getByRole("button", { name: "Suggest tags" }));
    await user.click(await screen.findByRole("button", { name: "Add tag project" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText(/Saved/);
    const patch = fetchMock.mock.calls.find(
      (call) =>
        String(call[0]).endsWith("/documents/doc-1") &&
        (call[1] as RequestInit | undefined)?.method === "PATCH",
    );
    expect(patch).toBeTruthy();
    const body = JSON.parse((patch?.[1] as RequestInit).body as string);
    expect(body.tag_names).toEqual(["project"]);
    expect(body).not.toHaveProperty("content");
  });

  it("saves summary, source URL and archive state from the editor", async () => {
    const fetchMock = makeFetch((method, url, init) => {
      if (url.endsWith("/documents/doc-1") && method === "PATCH") {
        const body = JSON.parse((init?.body as string) ?? "{}");
        return jsonResponse({
          ...baseDocument,
          title: body.title,
          content: body.content,
          summary: body.summary,
          source_url: body.source_url,
          archived_at: body.archived ? "2026-12-22T10:00:00Z" : null,
          version: 2,
          tags: [],
        });
      }
      return undefined;
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    await user.type(await screen.findByLabelText("Summary / key points"), "Key points");
    await user.type(screen.getByLabelText("Source URL"), "https://example.com/x");
    await user.click(screen.getByRole("button", { name: "Archive note" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const patch = fetchMock.mock.calls.find(
        (call) =>
          String(call[0]).endsWith("/documents/doc-1") &&
          (call[1] as RequestInit | undefined)?.method === "PATCH",
      );
      expect(patch).toBeTruthy();
      const body = JSON.parse((patch?.[1] as RequestInit).body as string);
      expect(body.summary).toBe("Key points");
      expect(body.source_url).toBe("https://example.com/x");
      expect(body.archived).toBe(true);
    });
    expect(screen.getByRole("button", { name: "Unarchive note" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export Markdown" })).toBeInTheDocument();
    expect(screen.getByText("Share link")).toBeInTheDocument();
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
    expect(screen.queryByRole("button", { name: "Suggest tags" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Archive note" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create read-only link" })).not.toBeInTheDocument();
  });

  it("uses the collaborative surface when a realtime token is issued and saves metadata without content", async () => {
    const fetchMock = makeFetch((method, url, init) => {
      if (url.endsWith("/realtime-token") && method === "POST") {
        return jsonResponse({
          token: "rt-token",
          room: `tenant:ws-1:doc:doc-1`,
          url: "wss://realtime.test/realtime",
          expires_in: 900,
          readonly: false,
          user: { id: "user-1", name: "Rita", color: "#1d4ed8" },
        });
      }
      if (url.endsWith("/documents/doc-1") && method === "PATCH") {
        const body = JSON.parse((init?.body as string) ?? "{}");
        return jsonResponse({
          ...baseDocument,
          title: body.title ?? baseDocument.title,
          version: (body.expected_version ?? 1) + 1,
        });
      }
      return undefined;
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderEditor();

    const collab = await screen.findByLabelText("collab-Content");
    expect(collab).toHaveValue("Hello");
    expect(await screen.findByText(/Live/)).toBeInTheDocument();

    // Content edits go through Yjs, not the legacy content PATCH.
    fireEvent.change(collab, { target: { value: "Live changed" } });
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Saved/)).toBeInTheDocument();

    // Metadata edits send PATCH without content and without legacy save_source.
    const title = screen.getByLabelText("Title");
    await user.clear(title);
    await user.type(title, "Live title");
    fireEvent.blur(title, { relatedTarget: null });
    await waitFor(() => {
      const patches = fetchMock.mock.calls.filter(
        (call) =>
          String(call[0]).endsWith("/documents/doc-1") &&
          (call[1] as RequestInit | undefined)?.method === "PATCH",
      );
      const patch = patches[patches.length - 1];
      expect(patch).toBeTruthy();
      const body = JSON.parse((patch?.[1] as RequestInit).body as string);
      expect(body.title).toBe("Live title");
      expect(body).not.toHaveProperty("content");
      expect(body).toHaveProperty("tag_names");
    });
  });
});
