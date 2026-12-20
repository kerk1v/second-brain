import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TrashView } from "@/components/trash-view";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = {
  id: "ws-1",
  slug: "personal",
  name: "Personal",
  role: "owner",
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderTrash(role: Workspace["role"] = "owner") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <TrashView userId="user-1" workspace={{ ...workspace, role }} />
    </QueryClientProvider>,
  );
}

const trashed = {
  id: "doc-9",
  title: "Old draft",
  version: 2,
  created_at: "2026-12-18T10:00:00Z",
  updated_at: "2026-12-20T09:00:00Z",
  space_id: null,
  inbox: true,
  deleted_at: "2026-12-20T11:30:00Z",
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("TrashView", () => {
  it("lists trashed notes and restores one", async () => {
    let items = [trashed];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/trash") && method === "GET") {
        return jsonResponse({ items });
      }
      if (url.endsWith("/documents/doc-9/restore") && method === "POST") {
        items = [];
        return jsonResponse({
          ...trashed,
          deleted_at: undefined,
          content: { schema_version: 2, doc: { type: "doc", content: [] } },
          plaintext: "",
          created_by: "user-1",
          updated_by: "user-1",
          content_hash: "h",
          tags: [],
        });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderTrash();

    expect(await screen.findByText("Old draft")).toBeInTheDocument();
    expect(screen.getByText(/Deleted \d/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Restore Old draft" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/documents/doc-9/restore") &&
            (call[1] as RequestInit | undefined)?.method === "POST",
        ),
      ).toBe(true),
    );
    expect(await screen.findByText("Trash is empty.")).toBeInTheDocument();
  });

  it("requires confirmation before deleting forever", async () => {
    let items = [trashed];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/trash") && method === "GET") {
        return jsonResponse({ items });
      }
      if (url.endsWith("/trash/doc-9") && method === "DELETE") {
        items = [];
        return new Response(null, { status: 204 });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderTrash();

    await screen.findByText("Old draft");
    await user.click(screen.getByRole("button", { name: "Delete forever Old draft" }));
    expect(screen.getByText("Delete forever? This cannot be undone.")).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(
        (call) => (call[1] as RequestInit | undefined)?.method === "DELETE",
      ),
    ).toBe(false);

    // Cancel keeps the note.
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText("Delete forever? This cannot be undone.")).not.toBeInTheDocument();
    expect(screen.getByText("Old draft")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete forever Old draft" }));
    await user.click(screen.getByRole("button", { name: "Delete forever" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/trash/doc-9") &&
            (call[1] as RequestInit | undefined)?.method === "DELETE",
        ),
      ).toBe(true),
    );
    expect(await screen.findByText("Trash is empty.")).toBeInTheDocument();
  });

  it("explains that viewers cannot use Trash and skips the request", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    renderTrash("viewer");
    expect(
      await screen.findByText("Trash is available to workspace members with edit access."),
    ).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
