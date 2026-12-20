import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DocumentsPanel } from "@/components/documents-panel";
import type { Workspace } from "@/lib/types";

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

afterEach(() => {
  push.mockReset();
  vi.restoreAllMocks();
});

describe("DocumentsPanel", () => {
  it("lists documents with tenant-scoped requests", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        items: [
          {
            id: "doc-1",
            title: "First note",
            version: 1,
            created_at: "2026-12-18T10:00:00Z",
            updated_at: "2026-12-18T10:00:00Z",
          },
        ],
        next_cursor: null,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    renderWithQuery(<DocumentsPanel userId="user-1" workspace={workspace} />);

    expect(await screen.findByText("First note")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/backend/v1/workspaces/ws-1/documents",
      expect.objectContaining({ cache: "no-store" }),
    );
    const link = screen.getByRole("link", { name: /First note/ });
    expect(link).toHaveAttribute("href", "/app/ws-1/doc/doc-1");
  });

  it("creates a note from the empty state and opens it", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }))
      .mockResolvedValueOnce(
        jsonResponse(
          {
            id: "doc-new",
            title: "",
            version: 1,
            content: {
            schema_version: 2,
            doc: { type: "doc", content: [{ type: "paragraph" }] },
          },
            plaintext: "",
            created_by: "user-1",
            updated_by: "user-1",
            created_at: "2026-12-18T10:00:00Z",
            updated_at: "2026-12-18T10:00:00Z",
          },
          201,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithQuery(<DocumentsPanel userId="user-1" workspace={workspace} />);

    await screen.findByText("No notes yet. Create the first one.");
    await user.click(screen.getByRole("button", { name: "New note" }));
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith("/app/ws-1/doc/doc-new"),
    );
    const postCall = fetchMock.mock.calls.find(
      (call) => (call[1] as RequestInit | undefined)?.method === "POST",
    );
    expect(postCall?.[0]).toBe("/api/backend/v1/workspaces/ws-1/documents");
  });

  it("disables creation for viewers", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ items: [], next_cursor: null })),
    );
    renderWithQuery(
      <DocumentsPanel
        userId="user-1"
        workspace={{ ...workspace, role: "viewer" }}
      />,
    );
    expect(await screen.findByRole("button", { name: "New note" })).toBeDisabled();
    expect(
      screen.getByText("You have view-only access in this workspace."),
    ).toBeInTheDocument();
  });

  it("shows an error with retry", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(
          {
            type: "urn:secondbrain:problem:workspace-access-denied",
            title: "Workspace access denied",
            status: 403,
            detail: "You do not have access to this workspace",
          },
          403,
        ),
      )
      .mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithQuery(<DocumentsPanel userId="user-1" workspace={workspace} />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "You do not have access to this workspace",
    );
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText("No notes yet. Create the first one."),
    ).toBeInTheDocument();
  });

  it("has no serious accessibility violations", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ items: [], next_cursor: null })),
    );
    const { container } = renderWithQuery(
      <DocumentsPanel userId="user-1" workspace={workspace} />,
    );
    await screen.findByText("No notes yet. Create the first one.");
    // Viewers have no create action; render as owner here to check the page chrome.
    const results = await axe(container);
    expect(results.violations).toEqual([]);
  });

  it("deletes a note with confirmation and offers Undo from the list", async () => {
    const summary = {
      id: "doc-1",
      title: "First note",
      version: 1,
      created_at: "2026-12-18T10:00:00Z",
      updated_at: "2026-12-18T10:00:00Z",
      space_id: null,
      inbox: true,
    };
    let deleted = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/documents/doc-1") && method === "DELETE") {
        deleted = true;
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/documents/doc-1/restore") && method === "POST") {
        deleted = false;
        return jsonResponse({
          ...summary,
          content: {
            schema_version: 2,
            doc: { type: "doc", content: [{ type: "paragraph" }] },
          },
          plaintext: "",
          created_by: "user-1",
          updated_by: "user-1",
          content_hash: "h",
          tags: [],
        });
      }
      if (url.includes("/documents")) {
        return jsonResponse({ items: deleted ? [] : [summary], next_cursor: null });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithQuery(<DocumentsPanel userId="user-1" workspace={workspace} />);

    expect(await screen.findByText("First note")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Delete note/ }));
    expect(screen.getByText("Delete this note?")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/documents/doc-1") &&
            (call[1] as RequestInit | undefined)?.method === "DELETE",
        ),
      ).toBe(true),
    );
    expect(await screen.findByText(/moved to Trash/)).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByText("First note")).not.toBeInTheDocument(),
    );

    await user.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/documents/doc-1/restore") &&
            (call[1] as RequestInit | undefined)?.method === "POST",
        ),
      ).toBe(true),
    );
    await waitFor(() =>
      expect(screen.queryByText(/moved to Trash/)).not.toBeInTheDocument(),
    );
    expect(await screen.findByText("First note")).toBeInTheDocument();
  });

  it("does not render delete actions for viewers", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse({
          items: [
            {
              id: "doc-1",
              title: "First note",
              version: 1,
              created_at: "2026-12-18T10:00:00Z",
              updated_at: "2026-12-18T10:00:00Z",
            },
          ],
          next_cursor: null,
        }),
      ),
    );
    renderWithQuery(
      <DocumentsPanel
        userId="user-1"
        workspace={{ ...workspace, role: "viewer" }}
      />,
    );
    expect(await screen.findByText("First note")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Delete note/ })).not.toBeInTheDocument();
  });
});
